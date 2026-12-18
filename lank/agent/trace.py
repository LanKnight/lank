"""
agent/trace.py - 可观测 trace：一次任务 = 一个 run，一行一个 JSON 事件

事件流是 CLI / TUI / 后续网页共用的“事实源”：
  - AgentLoop / Executor / AIClient 在关键节点 emit
  - 每个 run 追加写入 ~/.lank/runs/<run_id>.jsonl
  - `lank runs list` / `lank runs show <run_id>` 回放
  - 网页可直接读同一份 JSONL（或通过 listener 实时接收事件做 SSE 推送）

事件字段固定：{"run_id", "ts", "phase", "type", "data"}
常用 type：
  run_start / run_end / run_aborted
  phase_start / phase_end
  plan_created / plan_confirmed / plan_abandoned / plan_resumed
  step_start / step_end
  tool_call / tool_result / tool_denied / tool_truncated / tool_retry / tool_idempotent_hit / sandbox_denied
  approval（人工/自动审批记录：计划确认、工具审批、终审）
  llm_request（每次请求的上下文构成：system/tools/messages 字符数）
  model_fallback / structured_output_degraded（模型降级路由与结构化输出降级）
  memory_retrieve / memory_inject（记忆检索候选与注入用量）
  kb_retrieve / kb_ingest（RAG 知识库检索命中与入库）
  subagent_start / subagent_end（独立上下文子智能体委派与摘要）
  skill_load（按需加载 SKILL.md 技能正文）
  api_blocked（限流/配额/熔断拦截记录）
  review
"""

import json
import re
import threading
import time
import uuid
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..logs import get_logger

logger = get_logger("agent.trace")

# 轨迹目录（测试可 monkeypatch 成临时目录，避免污染真实 ~/.lank）
RUNS_DIR = Path.home() / ".lank" / "runs"
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# 当前线程/上下文里正在跑的 recorder：AIClient / Executor 通过它把事件写进当前 run
_active_trace: ContextVar[Optional["TraceRecorder"]] = ContextVar(
    "lank_active_trace", default=None,
)


def new_run_id() -> str:
    """生成可按时间排序的 run_id：YYYYMMDD_HHMMSS_<6位随机>"""
    return f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"


def _safe_run_id(run_id: str) -> str:
    value = str(run_id or "").strip()
    if not value or not _RUN_ID_RE.match(value):
        raise ValueError(f"非法 run_id: {run_id!r}")
    return value


def run_path(run_id: str) -> Path:
    """run 的 JSONL 文件路径（拒绝路径穿越）"""
    return Path(RUNS_DIR) / f"{_safe_run_id(run_id)}.jsonl"


class TraceRecorder:
    """把事件追加写入单个 run 的 JSONL，并可选同步分发给实时监听器"""

    def __init__(self, run_id: str, path: Optional[Path] = None,
                 listener: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.run_id = _safe_run_id(run_id)
        self.path: Path = Path(path) if path is not None else run_path(self.run_id)
        self.listener = listener
        self.phase: str = ""
        self._lock = threading.Lock()

    def set_phase(self, phase: str) -> None:
        """更新当前阶段（后续未显式指定 phase 的事件沿用它）"""
        self.phase = phase or ""

    def emit(self, event_type: str, data: Optional[Dict[str, Any]] = None,
             phase: Optional[str] = None) -> Dict[str, Any]:
        """追加一条事件；落盘或监听器失败都不影响主流程"""
        event: Dict[str, Any] = {
            "run_id": self.run_id,
            "ts": round(time.time(), 3),
            "phase": self.phase if phase is None else (phase or ""),
            "type": str(event_type),
            "data": data or {},
        }
        line = json.dumps(event, ensure_ascii=False, default=str) + "\n"
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(line)
        except Exception as e:
            logger.debug("trace 落盘失败（不影响主流程）: %s", e)
        if self.listener is not None:
            try:
                self.listener(event)
            except Exception as e:
                logger.debug("trace 监听器异常（已忽略）: %s", e)
        return event


# ── 当前活动 recorder（ContextVar，线程/异步上下文隔离）──

def set_active_trace(recorder: Optional[TraceRecorder]):
    """设置当前上下文的活动 recorder，返回可用于 reset 的 token"""
    return _active_trace.set(recorder)


def reset_active_trace(token) -> None:
    try:
        _active_trace.reset(token)
    except Exception:
        pass


def get_active_trace() -> Optional[TraceRecorder]:
    return _active_trace.get()


def emit_event(event_type: str, data: Optional[Dict[str, Any]] = None,
               phase: Optional[str] = None) -> None:
    """向当前活动 recorder 发事件（无活动 run 时静默 no-op）"""
    recorder = _active_trace.get()
    if recorder is not None:
        recorder.emit(event_type, data, phase)


# ── 读取 / 汇总 / 展示 ──

def _read_events(path: Path) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    events.append(event)
    except OSError:
        pass
    return events


def load_run(run_id: str) -> List[Dict[str, Any]]:
    """读取一次 run 的全部事件（跳过损坏行）"""
    path = run_path(run_id)
    if not path.exists():
        raise FileNotFoundError(f"未找到任务轨迹: {run_id}")
    return _read_events(path)


def summarize_events(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """从事件列表汇总任务级信息（列表/回放/网页卡片共用）"""
    started_at: Optional[float] = None
    ended_at: Optional[float] = None
    summary: Dict[str, Any] = {
        "run_id": "",
        "input": "",
        "goal": "",
        "started_at": None,
        "ended_at": None,
        "duration_s": 0.0,
        "events_count": len(events),
        "success": None,
        "phase": "",
        "aborted_reason": "",
        "resumed_from": "",
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
        "steps_total": 0,
        "steps_done": 0,
        "tool_calls": 0,
    }
    for event in events:
        etype = event.get("type")
        data = event.get("data") or {}
        if not summary["run_id"]:
            summary["run_id"] = str(event.get("run_id", "") or "")
        if etype == "run_start":
            try:
                started_at = float(event.get("ts"))
            except (TypeError, ValueError):
                started_at = None
            summary["input"] = str(data.get("input", "") or "")
            if data.get("resumed_from"):
                summary["resumed_from"] = str(data.get("resumed_from"))
        elif etype in ("plan_created", "plan_resumed"):
            summary["goal"] = str(data.get("goal", "") or "")
            steps = data.get("steps") or []
            if isinstance(steps, list):
                summary["steps_total"] = len(steps)
        elif etype == "step_end":
            if data.get("status") == "done":
                summary["steps_done"] += 1
        elif etype == "tool_call":
            summary["tool_calls"] += 1
        elif etype == "run_aborted":
            summary["aborted_reason"] = str(data.get("reason", "") or "")
        elif etype == "run_end":
            try:
                ended_at = float(event.get("ts"))
            except (TypeError, ValueError):
                ended_at = None
            summary["success"] = data.get("success")
            summary["phase"] = str(data.get("phase", "") or "")
            usage = data.get("usage") or {}
            if isinstance(usage, dict):
                summary["prompt_tokens"] = int(usage.get("prompt_tokens", 0) or 0)
                summary["completion_tokens"] = int(usage.get("completion_tokens", 0) or 0)
                summary["total_tokens"] = int(usage.get("total_tokens", 0) or 0)
    if started_at is not None:
        summary["started_at"] = started_at
    if ended_at is not None:
        summary["ended_at"] = ended_at
    if started_at is not None and ended_at is not None:
        summary["duration_s"] = round(max(0.0, ended_at - started_at), 2)
    return summary


def list_runs(limit: int = 20) -> List[Dict[str, Any]]:
    """列出最近的 run（按文件修改时间倒序）"""
    base = Path(RUNS_DIR)
    if not base.exists():
        return []
    try:
        files = sorted(base.glob("*.jsonl"),
                       key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    runs: List[Dict[str, Any]] = []
    for path in files[:max(0, int(limit))]:
        events = _read_events(path)
        summary = summarize_events(events)
        if not summary["run_id"]:
            summary["run_id"] = path.stem
        try:
            summary["mtime"] = path.stat().st_mtime
        except OSError:
            summary["mtime"] = 0
        # 附加 checkpoint 状态：是否可恢复（lank resume）
        try:
            from .checkpoint import is_resumable_state, load_state
            state = load_state(summary["run_id"])
            if isinstance(state, dict):
                summary["run_status"] = str(state.get("status") or "")
                summary["resumable"] = bool(is_resumable_state(state))
                summary["resumed_by"] = str(state.get("resumed_by") or "")
                summary["parent_run_id"] = str(state.get("parent_run_id") or "")
            else:
                summary["run_status"] = ""
                summary["resumable"] = False
        except Exception:
            summary["run_status"] = ""
            summary["resumable"] = False
        runs.append(summary)
    return runs


def _preview(value: Any, limit: int = 80) -> str:
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, default=str)
    else:
        text = str(value)
    text = " ".join(text.split())
    if limit > 0 and len(text) > limit:
        return text[: max(0, limit - 1)] + "…"
    return text


def format_event(event: Dict[str, Any]) -> str:
    """把单条事件格式化为终端可读的一行"""
    ts = event.get("ts")
    try:
        hms = datetime.fromtimestamp(float(ts)).strftime("%H:%M:%S")
    except (TypeError, ValueError, OSError):
        hms = "--:--:--"
    etype = str(event.get("type", "?"))
    phase = str(event.get("phase", "") or "")
    data = event.get("data") or {}
    detail = ""
    if etype == "run_start":
        detail = f"input={_preview(data.get('input', ''), 80)}"
    elif etype == "phase_start":
        detail = f"{data.get('name', phase)}"
    elif etype == "phase_end":
        detail = (
            f"{data.get('name', phase)} duration={data.get('duration_ms', 0)}ms "
            f"tokens={data.get('total_tokens', 0)}"
        )
    elif etype == "plan_created":
        detail = (
            f"goal={_preview(data.get('goal', ''), 60)} "
            f"steps={len(data.get('steps') or [])}"
        )
    elif etype == "plan_confirmed":
        detail = f"auto={bool(data.get('auto', False))}"
    elif etype == "plan_abandoned":
        detail = "用户取消计划"
    elif etype == "plan_resumed":
        detail = (
            f"from={data.get('from_run_id', '')} "
            f"goal={_preview(data.get('goal', ''), 50)} "
            f"steps={data.get('steps_done', 0)}/{data.get('steps_total', 0)} 已做"
        )
    elif etype == "step_start":
        detail = f"#{data.get('step_id')} {data.get('title', '')}"
    elif etype == "step_end":
        detail = (
            f"#{data.get('step_id')} {data.get('status', '')} "
            f"{data.get('duration_ms', 0)}ms "
            f"{_preview(data.get('summary', ''), 60)}"
        )
    elif etype == "tool_call":
        detail = f"{data.get('name', '')} {_preview(data.get('args_preview', ''), 80)}"
    elif etype == "tool_denied":
        detail = f"{data.get('name', '')} 已拒绝（{data.get('reason', '')}）"
    elif etype == "tool_result":
        status = "ok" if data.get("ok") else "fail"
        code = data.get("error_code") or ""
        code_text = f"[{code}]" if code else ""
        attempts = int(data.get("attempts") or 1)
        retry_text = f" attempts={attempts}" if attempts > 1 else ""
        detail = (
            f"{data.get('name', '')} {status}{code_text} {data.get('duration_ms', 0)}ms"
            f"{retry_text} {_preview(data.get('result_preview', ''), 60)}"
        )
    elif etype == "tool_retry":
        detail = (
            f"{data.get('name', '')} attempt={data.get('attempt', 0)}/"
            f"{data.get('max_attempts', 1)} [{data.get('error_code', '')}] "
            f"{_preview(data.get('message', ''), 60)}"
        )
    elif etype == "tool_idempotent_hit":
        detail = (
            f"{data.get('name', '')} key={data.get('key', '')} "
            f"chars={data.get('chars', 0)}（命中幂等缓存，跳过重复执行）"
        )
    elif etype == "api_blocked":
        detail = (
            f"reason={data.get('reason', '')} "
            f"{data.get('detail') or _preview(data, 80)}"
        )
    elif etype == "tool_truncated":
        detail = (
            f"{data.get('tool', '')} {data.get('raw_chars', 0)}->"
            f"{data.get('kept_chars', 0)} chars (limit={data.get('limit', 0)})"
        )
    elif etype == "sandbox_denied":
        detail = (
            f"{data.get('tool', '')} 越界 path={_preview(data.get('path', ''), 60)} "
            f"workspace={data.get('workspace', '')}"
        )
    elif etype == "llm_request":
        ctx = data.get("context") or {}
        detail = (
            f"{data.get('model', '')} stream={bool(data.get('stream'))} "
            f"total={ctx.get('total_chars', 0)} chars "
            f"(system={ctx.get('system_chars', 0)} tools={ctx.get('tools_chars', 0)}"
            f"/{ctx.get('tools_count', 0)}个 messages={ctx.get('messages_chars', 0)})"
        )
    elif etype == "model_fallback":
        detail = (
            f"{data.get('from', '')} -> {data.get('to', '')} "
            f"reason={_preview(data.get('reason', ''), 60)}"
        )
    elif etype == "structured_output_degraded":
        detail = (
            f"{data.get('from', '')} -> {data.get('to', '')} "
            f"reason={_preview(data.get('reason', ''), 60)}"
        )
    elif etype == "kb_retrieve":
        detail = (
            f"query={_preview(data.get('query', ''), 40)} "
            f"hits={data.get('hits', 0)} "
            f"top={_preview(data.get('top', ''), 50)}"
        )
    elif etype == "kb_ingest":
        detail = (
            f"doc={data.get('doc_id', '')} chunks={data.get('chunks', 0)} "
            f"source={_preview(data.get('source', ''), 50)}"
        )
    elif etype == "subagent_start":
        detail = (
            f"depth={data.get('depth', 0)} tools={data.get('tools_available', 0)} "
            f"task={_preview(data.get('task', ''), 60)}"
        )
    elif etype == "subagent_end":
        ok = bool(data.get("ok"))
        if ok:
            detail = (
                f"ok depth={data.get('depth', 0)} tokens+={data.get('tokens_used', 0)} "
                f"{data.get('duration_ms', 0)}ms chars={data.get('summary_chars', 0)} "
                f"{_preview(data.get('summary_preview', ''), 60)}"
            )
        else:
            detail = (
                f"fail depth={data.get('depth', 0)} {data.get('duration_ms', 0)}ms "
                f"error={_preview(data.get('error', ''), 80)}"
            )
    elif etype == "skill_load":
        ref = data.get("reference") or ""
        ref_text = f" ref={_preview(ref, 50)}" if ref else ""
        detail = (
            f"{data.get('name', '')}{ref_text} chars={data.get('chars', 0)} "
            f"truncated={bool(data.get('truncated'))}"
        )
    elif etype == "memory_retrieve":
        f = data.get("facts") or {}
        s = data.get("summaries") or {}
        p = data.get("procedures") or {}
        detail = (
            f"query={_preview(data.get('query', ''), 40)} "
            f"facts={f.get('kept', 0)}/{f.get('total', 0)} "
            f"summaries={s.get('kept', 0)}/{s.get('total', 0)} "
            f"procedures={p.get('kept', 0)}/{p.get('total', 0)}"
        )
    elif etype == "run_aborted":
        detail = (
            f"reason={data.get('reason', '')} "
            f"tokens={data.get('used_tokens', 0)}/{data.get('max_tokens', 0)} "
            f"elapsed={data.get('elapsed_s', 0)}s/{data.get('timeout_s', 0)}s "
            f"steps={data.get('steps_done', 0)}/{data.get('steps_total', 0)}"
        )
    elif etype == "memory_inject":
        detail = (
            f"chars={data.get('chars', 0)}/{data.get('max_chars', 0)} "
            f"truncated={bool(data.get('truncated'))} "
            f"source={data.get('source', '-')} {_preview(data.get('preview', ''), 50)}"
        )
    elif etype == "approval":
        name = data.get("name") or data.get("kind", "")
        detail = (
            f"{data.get('kind', '')} {name} "
            f"approved={bool(data.get('approved'))} source={data.get('source', '')}"
        )
    elif etype == "review":
        if data.get("deliverable") is None:
            detail = "审核未提交判定"
        else:
            detail = (
                f"deliverable={bool(data.get('deliverable'))} "
                f"issues={data.get('issues_count', 0)} "
                f"new_steps={data.get('new_steps_count', 0)} "
                f"{_preview(data.get('summary', ''), 60)}"
            )
    elif etype == "run_end":
        usage = data.get("usage") or {}
        detail = (
            f"success={data.get('success')} phase={data.get('phase', '')} "
            f"duration={data.get('duration_ms', 0)}ms "
            f"tokens={usage.get('total_tokens', 0) if isinstance(usage, dict) else 0}"
        )
    else:
        detail = _preview(data, 100)
    phase_text = (phase or "-").ljust(8)
    return f"{hms} [{phase_text}] {etype:15s} {detail}".rstrip()
