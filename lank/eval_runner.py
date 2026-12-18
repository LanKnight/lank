"""
eval_runner.py - 任务级评测核心（`lank eval`）

设计目标：改提示词 / 换模型 / 调工具集后，能用固定任务集 + 客观断言量化「是不是变好了」：
  - 每个任务在独立工作区（临时目录）里跑完整 AgentLoop（PLAN → ACT → REVIEW）
  - 断言只检查客观产物：文件存在/内容包含/不包含/命令退出码与 stdout
  - 输出通过率、耗时、token（总分与分阶段）、每个断言的明细节
  - 每次运行报告追加到 ~/.lank/evals/<suite>.jsonl，便于与上一次结果对比

评测集格式（JSON）：
{
  "name": "smoke",
  "description": "...",
  "tasks": [
    {
      "id": "hello_file",
      "prompt": "任务文本（传给 Agent 的用户输入）",
      "assertions": [
        {"type": "file_exists", "path": "hello.txt", "non_empty": true},
        {"type": "file_contains", "path": "hello.txt", "text": "Hello LANK"},
        {"type": "file_not_contains", "path": "hello.txt", "text": "TODO"},
        {"type": "command", "command": ["{python}", "add.py"],
         "expect_exit_code": 0, "expect_stdout_contains": "5"}
      ]
    }
  ]
}

断言类型：file_exists / file_contains / file_not_contains / command
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import working_dir_override
from .logs import get_logger

logger = get_logger("eval_runner")

# 历史报告目录（测试可 monkeypatch）
EVAL_REPORTS_DIR = Path.home() / ".lank" / "evals"


# ── 评测集加载 ──

def evals_roots() -> List[Path]:
    """查找评测集的根目录：当前目录 ./evals 与仓库根 evals/"""
    here = Path(__file__).resolve()
    roots = [Path.cwd() / "evals", here.parent.parent / "evals"]
    uniq: List[Path] = []
    for r in roots:
        if r not in uniq:
            uniq.append(r)
    return uniq


def resolve_suite_path(name_or_path: str) -> Path:
    """把 suite 名称（如 smoke）或路径解析为实际 JSON 文件"""
    raw = str(name_or_path)
    p = Path(raw)
    if p.exists():
        if p.is_dir():
            cand = p / "suite.json"
            if cand.exists():
                return cand
            raise FileNotFoundError(f"目录中没有 suite.json: {p}")
        return p.resolve()
    names = [raw] if raw.lower().endswith(".json") else [raw + ".json"]
    searched = []
    for base in evals_roots():
        for n in names:
            cand = base / n
            searched.append(str(cand))
            if cand.exists():
                return cand.resolve()
    raise FileNotFoundError(
        f"找不到评测集: {raw}（已查找: {', '.join(searched) or raw}）"
    )


def load_suite(suite_path: Any) -> Dict[str, Any]:
    """读取并校验评测集 JSON"""
    path = Path(suite_path)
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("评测集顶层必须是 JSON 对象")
    tasks = data.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("评测集必须包含非空 tasks 列表")
    seen_ids = set()
    for i, task in enumerate(tasks, 1):
        if not isinstance(task, dict):
            raise ValueError(f"第 {i} 个任务不是对象")
        tid = str(task.get("id") or "").strip()
        if not tid:
            raise ValueError(f"第 {i} 个任务缺少 id")
        if tid in seen_ids:
            raise ValueError(f"任务 id 重复: {tid}")
        seen_ids.add(tid)
        if not str(task.get("prompt") or "").strip():
            raise ValueError(f"任务 {tid} 缺少 prompt")
        assertions = task.get("assertions")
        if not isinstance(assertions, list) or not assertions:
            raise ValueError(f"任务 {tid} 必须至少有一个 assertion")
    data.setdefault("name", path.stem)
    data.setdefault("description", "")
    return data


# ── 断言评估 ──

def _safe_join(workspace: Path, rel: str) -> Path:
    """断言路径必须在工作区内（防 ../ 与绝对路径越界）"""
    target = Path(rel)
    if target.is_absolute():
        raise ValueError(f"断言路径必须为相对工作区路径: {rel}")
    base = workspace.resolve()
    resolved = (base / target).resolve()
    try:
        resolved.relative_to(base)
    except ValueError:
        raise ValueError(f"断言路径越出工作区: {rel}")
    return resolved


def _matches(content: str, needles: Any, case_sensitive: bool = True) -> List[str]:
    items = needles if isinstance(needles, list) else [needles]
    haystack = content if case_sensitive else content.lower()
    missing = []
    for n in items:
        needle = str(n)
        target = needle if case_sensitive else needle.lower()
        if target not in haystack:
            missing.append(needle)
    return missing


def _build_command(command: Any) -> List[str]:
    if isinstance(command, (list, tuple)):
        return [str(part).replace("{python}", sys.executable) for part in command]
    text = str(command)
    if "{python}" in text:
        text = text.replace("{python}", shlex.quote(sys.executable))
    return shlex.split(text)


def check_assertion(assertion: Dict[str, Any], workspace: Path,
                    timeout: float = 60.0) -> Dict[str, Any]:
    """执行单条断言，返回 {type, ok, detail}（异常一律转成失败而非抛出）"""
    atype = str(assertion.get("type") or "").strip()
    ws = Path(workspace)
    try:
        if atype == "file_exists":
            rel = str(assertion.get("path", ""))
            target = _safe_join(ws, rel)
            ok = target.exists()
            detail = f"{rel} 存在" if ok else f"{rel} 不存在"
            if ok and assertion.get("non_empty"):
                ok = target.is_file() and target.stat().st_size > 0
                detail += " 且非空" if ok else " 但为空/不是文件"
            return {"type": atype, "ok": bool(ok), "detail": detail}

        if atype in ("file_contains", "file_not_contains"):
            rel = str(assertion.get("path", ""))
            target = _safe_join(ws, rel)
            if not target.is_file():
                return {"type": atype, "ok": False, "detail": f"{rel} 不存在"}
            content = target.read_text(encoding="utf-8", errors="replace")
            needles = assertion.get("text")
            if needles is None:
                return {"type": atype, "ok": False, "detail": "断言缺少 text"}
            case_sensitive = bool(assertion.get("case_sensitive", True))
            missing = _matches(content, needles, case_sensitive)
            hit = not missing
            if atype == "file_contains":
                if hit:
                    return {"type": atype, "ok": True, "detail": f"{rel} 包含期望内容"}
                return {"type": atype, "ok": False,
                        "detail": f"{rel} 缺少: {', '.join(missing[:3])}"}
            # file_not_contains：期望「不出现」
            if hit:
                return {"type": atype, "ok": False,
                        "detail": f"{rel} 出现了不应包含的内容: {', '.join(missing[:3])}"}
            return {"type": atype, "ok": True, "detail": f"{rel} 未出现禁用内容"}

        if atype == "command":
            if "command" not in assertion:
                return {"type": atype, "ok": False, "detail": "断言缺少 command"}
            args = _build_command(assertion.get("command"))
            expect_code = int(assertion.get("expect_exit_code", 0))
            expect_out = assertion.get("expect_stdout_contains")
            proc = subprocess.run(
                args,
                cwd=str(ws),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=float(assertion.get("timeout", timeout)),
            )
            ok = proc.returncode == expect_code
            detail = f"exit={proc.returncode}（期望 {expect_code}）"
            if ok and expect_out is not None:
                missing = _matches(proc.stdout or "", expect_out)
                if missing:
                    ok = False
                    detail += f"；stdout 缺少: {', '.join(missing[:3])}"
                else:
                    detail += "；stdout 命中"
            return {"type": atype, "ok": bool(ok), "detail": detail}

        return {"type": atype or "unknown", "ok": False,
                "detail": f"未知断言类型: {atype or '(空)'}"}
    except subprocess.TimeoutExpired:
        return {"type": atype, "ok": False, "detail": "命令断言超时"}
    except Exception as e:
        return {"type": atype or "unknown", "ok": False,
                "detail": f"断言执行异常: {e}"}


def evaluate_assertions(task: Dict[str, Any],
                        workspace: Path) -> Tuple[bool, List[Dict[str, Any]]]:
    """按任务断言逐条判分；全部通过才算任务通过"""
    results = [check_assertion(a, workspace) for a in (task.get("assertions") or [])]
    passed = bool(results) and all(r["ok"] for r in results)
    return passed, results


# ── 运行任务与评测集 ──

@contextmanager
def _pushd(path: Path):
    prev = os.getcwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(prev)


def _default_client_factory():
    from .ai_client import AIClient
    client = AIClient()
    ready, msg = client.is_ready()
    if not ready:
        raise RuntimeError(msg)
    return client


def _sum_tokens(result: Any) -> Dict[str, int]:
    usage = getattr(result, "usage", None) or {}
    prompt = sum(int(u.get("prompt_tokens", 0) or 0) for u in usage.values())
    completion = sum(int(u.get("completion_tokens", 0) or 0) for u in usage.values())
    total = sum(int(u.get("total_tokens", 0) or 0) for u in usage.values())
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": total}


def run_task(task: Dict[str, Any], client: Any, workspace: Any) -> Dict[str, Any]:
    """在独立工作区运行单个评测任务并判分"""
    from .agent import AgentLoop
    from .agent.interaction import AutoInteraction

    ws = Path(workspace)
    ws.mkdir(parents=True, exist_ok=True)
    started = time.time()
    result = None
    error: Optional[str] = None
    try:
        # 同时切换进程 cwd 与 get_working_dir 覆盖，确保工具/命令/进度文件都落在隔离工作区
        with working_dir_override(str(ws)), _pushd(ws):
            loop = AgentLoop(client, callbacks=None, interaction=AutoInteraction(),
                             record_procedure=False)
            result = loop.run(str(task.get("prompt", "")))
    except Exception as e:
        logger.exception("评测任务 %s 执行异常", task.get("id"))
        error = f"{type(e).__name__}: {e}"
    duration_ms = int((time.time() - started) * 1000)
    passed, assertions = evaluate_assertions(task, ws)
    tokens = _sum_tokens(result) if result is not None else {
        "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0,
    }
    return {
        "id": str(task.get("id", "")),
        "passed": bool(passed),
        "agent_success": bool(getattr(result, "success", False)),
        "duration_ms": duration_ms,
        "tokens": tokens,
        "usage_by_phase": getattr(result, "usage", {}) or {},
        "run_id": getattr(result, "run_id", "") or "",
        "assertions": assertions,
        "error": error,
        "response_preview": str(getattr(result, "response", "") or "")[:300],
    }


def _safe_name(name: str, fallback: str = "suite") -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name or "")).strip("._")
    return safe or fallback


def build_report(suite_name: str, results: List[Dict[str, Any]],
                 duration_s: float, model: str = "") -> Dict[str, Any]:
    total = len(results)
    passed = sum(1 for r in results if r.get("passed"))
    return {
        "suite": suite_name,
        "model": model,
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "duration_s": round(float(duration_s), 2),
        "tasks_total": total,
        "tasks_passed": passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "total_tokens": sum(int(r["tokens"]["total_tokens"]) for r in results),
        "prompt_tokens": sum(int(r["tokens"]["prompt_tokens"]) for r in results),
        "completion_tokens": sum(int(r["tokens"]["completion_tokens"]) for r in results),
        "results": results,
    }


def run_suite(suite: Dict[str, Any], client_factory: Optional[Callable[[], Any]] = None,
              *, task_ids: Optional[List[str]] = None,
              work_root: Optional[Any] = None, cleanup: bool = True,
              model: Optional[str] = None) -> Dict[str, Any]:
    """运行整个评测集并返回报告（不读写历史文件，纯计算 + 临时工作区）"""
    suite_name = str(suite.get("name") or "suite")
    tasks = list(suite.get("tasks") or [])
    if task_ids:
        wanted = set(task_ids)
        tasks = [t for t in tasks if str(t.get("id")) in wanted]
        if not tasks:
            raise ValueError(f"没有匹配的任务 id: {', '.join(task_ids)}")

    factory = client_factory or _default_client_factory
    client = factory()
    if model and hasattr(client, "set_model"):
        try:
            client.set_model(model)
        except Exception as e:
            logger.warning("切换评测模型失败（继续用当前模型）: %s", e)

    own_root = work_root is None
    if own_root:
        base = Path(tempfile.mkdtemp(prefix=f"lank_eval_{_safe_name(suite_name)}_"))
    else:
        base = Path(work_root)
        base.mkdir(parents=True, exist_ok=True)
    will_cleanup = bool(cleanup and own_root)

    started = time.time()
    results: List[Dict[str, Any]] = []
    try:
        for task in tasks:
            tid = _safe_name(str(task.get("id")), "task")
            ws = base / tid
            if ws.exists():
                shutil.rmtree(ws, ignore_errors=True)
            ws.mkdir(parents=True, exist_ok=True)
            results.append(run_task(task, client, ws))
    finally:
        if will_cleanup:
            shutil.rmtree(base, ignore_errors=True)

    duration_s = time.time() - started
    report = build_report(
        suite_name, results, duration_s,
        model=str(model or getattr(client, "model", "") or ""),
    )
    report["workspace_root"] = None if will_cleanup else str(base)
    return report


# ── 历史报告与对比 ──

def _suite_history_file(suite_name: str) -> Path:
    return Path(EVAL_REPORTS_DIR) / f"{_safe_name(suite_name)}.jsonl"


def load_previous_report(suite_name: str) -> Optional[Dict[str, Any]]:
    """读取同评测集最近一次保存的报告（无则 None）"""
    path = _suite_history_file(suite_name)
    if not path.exists():
        return None
    last: Optional[Dict[str, Any]] = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(data, dict):
                    last = data
    except OSError:
        return None
    return last


def save_report(report: Dict[str, Any]) -> Path:
    """把报告追加写入 ~/.lank/evals/<suite>.jsonl"""
    path = _suite_history_file(str(report.get("suite") or "suite"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(report, ensure_ascii=False, default=str) + "\n")
    return path


def compare_reports(prev: Dict[str, Any], cur: Dict[str, Any]) -> Dict[str, Any]:
    """对比上一次与本次评测报告（通过率、成本、耗时、逐任务变化）"""
    if not prev or not cur:
        return {}
    prev_by = {str(r.get("id")): r for r in prev.get("results") or []}
    cur_by = {str(r.get("id")): r for r in cur.get("results") or []}
    common = sorted(set(prev_by) & set(cur_by))
    return {
        "prev_pass_rate": prev.get("pass_rate", 0.0),
        "cur_pass_rate": cur.get("pass_rate", 0.0),
        "pass_rate_delta": round(
            float(cur.get("pass_rate", 0.0) or 0.0)
            - float(prev.get("pass_rate", 0.0) or 0.0), 4,
        ),
        "prev_total_tokens": int(prev.get("total_tokens", 0) or 0),
        "cur_total_tokens": int(cur.get("total_tokens", 0) or 0),
        "tokens_delta": int(cur.get("total_tokens", 0) or 0)
                        - int(prev.get("total_tokens", 0) or 0),
        "prev_duration_s": prev.get("duration_s", 0.0),
        "cur_duration_s": cur.get("duration_s", 0.0),
        "duration_delta_s": round(
            float(cur.get("duration_s", 0.0) or 0.0)
            - float(prev.get("duration_s", 0.0) or 0.0), 2,
        ),
        "newly_passed": [i for i in common
                         if cur_by[i].get("passed") and not prev_by[i].get("passed")],
        "newly_failed": [i for i in common
                         if prev_by[i].get("passed") and not cur_by[i].get("passed")],
        "prev_model": prev.get("model", ""),
        "cur_model": cur.get("model", ""),
        "prev_started_at": prev.get("started_at", ""),
    }
