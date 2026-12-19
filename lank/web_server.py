"""
web_server.py - LANK 交互式学习网页（纯标准库 HTTP 服务 + 静态前端）

启动：
  lank web [--host 127.0.0.1] [--port 8765] [--no-open]
  或 python -m lank.web_server

页面（web/ 目录，无构建步骤）：
  从零搭建 mini-lank（项目蓝图 + 5 阶段 15 步：施工说明 / 结构可视化 / 补全代码过隐藏测试 / 导出 zip）
  / 概念卡（对照源码）/ 八股自测（记录进度）/ 任务轨迹（回放 + 发起实验任务）
  / 记忆解释 / 评测报告 / 求职指南

API（全部返回 JSON，本地只读为主）：
  GET  /api/overview            站点统计 + 学习阶段 + 快捷命令
  GET  /api/concepts            概念卡列表（元数据）
  GET  /api/concepts/<slug>     概念卡详情（含 Markdown 正文）
  GET  /api/quiz                八股题库（按分组）
  GET  /api/sources             资料索引
  GET  /api/career              求职指南 Markdown
  GET  /api/code?path=&start=&end=  仓库内文本文件片段（带行号范围，防路径越界）
  GET  /api/runs?limit=         最近任务轨迹列表（~/.lank/runs）
  GET  /api/runs/<run_id>       单次任务事件流（含逐条格式化行）
  POST /api/runs/start          在独立实验目录发起一次任务（后台线程，轮询 /api/runs/<id>）
  GET  /api/memory/explain?q=&top_k=  记忆检索可解释性
  GET  /api/eval/reports        评测集与最近报告（含与上次对比）
  GET  /api/course              项目搭建路线（项目树 / 阶段 / 步骤摘要 / 统计）
  GET  /api/course/steps/<id>   单步详情（施工讲义 / 可视化 / 八股 / 代码练习 / 配套骨架文件 / 参考来源）
  GET  /api/course/scaffold?path=  读取骨架提供的只读文件（如 minilank/llm.py）
  GET  /api/exercises/<id>/solution  代码练习参考实现（按需查看）
  POST /api/code/run            运行代码练习（{exercise_id, code, files?}，临时项目目录 + 隐藏测试）
  POST /api/project/export      导出完整 mini-lank 项目 zip（{files?}，未完成模块用参考实现补齐）

安全/隔离：
  - 默认只监听 127.0.0.1；静态文件与 /api/code 都做真实路径边界校验
  - 网页发起任务在 ~/.lank/web_workspaces/<run_id>/ 独立目录运行（不改用户工作目录、
    不写程序性记忆、AutoInteraction 自动确认），同一时刻只允许一个任务
  - 本模块不依赖 rich / prompt_toolkit / openai；未配置 API Key 时发起任务会快速失败并在轨迹中说明
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from .logs import get_logger

logger = get_logger("web")

REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = REPO_ROOT / "web"
CONTENT_DIR = REPO_ROOT / "content"
EVALS_DIR = REPO_ROOT / "evals"
WORKSPACES_DIR = Path.home() / ".lank" / "web_workspaces"

QUIZ_GROUP_TITLES = {
    "01-foundations": "Agent 基础与 ReAct / 规划",
    "02-tools-context": "工具调用与上下文工程",
    "03-memory-reliability": "记忆、可靠性与安全",
    "04-eval-protocols": "评测、协议与多智能体",
    "05-rag-api": "RAG 与模型接入工程",
    "06-career-interview": "框架对比与选型",
}

CONCEPT_ORDER = [
    "agent-basics",
    "react-planning",
    "tool-calling",
    "context-engineering",
    "memory",
    "rag",
    "api-engineering",
    "reliability-security",
    "evaluation-observability",
    "multi-agent-protocols",
    "frameworks",
]

TEXT_FILE_EXTS = {
    ".py", ".md", ".json", ".jsonl", ".toml", ".txt", ".js", ".css",
    ".html", ".yml", ".yaml", ".cfg", ".ini", ".cmd", ".sh",
}
MAX_CODE_BYTES = 512 * 1024
MAX_BODY_BYTES = 768 * 1024

LEARNING_STAGES = [
    {
        "n": "01",
        "title": "看懂 Agent 的骨架",
        "desc": "Agent = 模型 + 控制循环 + 工具 + 记忆；先分清 Workflow 与 Agent，以及规划三问。",
        "concepts": ["agent-basics", "react-planning"],
        "practice": "用 lank ai 或 lank run 发起一次任务，再执行 lank runs list 查看轨迹。",
    },
    {
        "n": "02",
        "title": "工具调用与上下文工程",
        "desc": "Function Calling 流程、工具 schema 与安全元数据、为什么按阶段裁剪工具、截断与上下文构成。",
        "concepts": ["tool-calling", "context-engineering"],
        "practice": "在「任务轨迹」回放里观察 llm_request / tool_result / tool_truncated 事件。",
    },
    {
        "n": "03",
        "title": "记忆、RAG 与可解释性",
        "desc": "四层记忆、加权检索打分、程序性记忆、最小 RAG 的切块/检索/引用与检索评测。",
        "concepts": ["memory", "rag"],
        "practice": "在「记忆解释」里输入查询，看每一维分数与最终注入文本。",
    },
    {
        "n": "04",
        "title": "可靠性、安全与恢复",
        "desc": "确认门 fail-closed、工作区沙箱、不可信内容标记、任务预算、断点恢复、熔断限流与幂等缓存。",
        "concepts": ["reliability-security"],
        "practice": "运行 lank eval 看自动化回归报告；触发预算中止后用 lank resume 续跑。",
    },
    {
        "n": "05",
        "title": "工程化、观测与框架选型",
        "desc": "API 接入工程、评测观测、MCP / Subagent / Skill，以及手写与 LangGraph 等框架的取舍。",
        "concepts": ["api-engineering", "evaluation-observability", "multi-agent-protocols", "frameworks"],
        "practice": "读完「求职指南」后用题库自测，并对照源码准备项目介绍与追问。",
    },
]

QUICK_COMMANDS = [
    {"cmd": 'lank run "创建 hello.txt 并读回确认"', "desc": "非交互执行一段任务并落盘轨迹"},
    {"cmd": "lank runs list", "desc": "查看最近任务（状态/耗时/token/步骤）"},
    {"cmd": "lank runs show <run_id>", "desc": "回放完整事件流（--json 输出原始事件）"},
    {"cmd": "lank eval smoke", "desc": "固定任务集 + 断言回归，与上次报告对比"},
    {"cmd": "lank memory explain 架构设计", "desc": "解释记忆为什么被召回 / 注入了什么"},
    {"cmd": "lank kb search 关键词", "desc": "检索本地 RAG 知识库并查看引用"},
    {"cmd": "lank mcp list", "desc": "查看已配置的 MCP 服务器与发现的工具"},
    {"cmd": "lank skill list", "desc": "查看本地技能索引（SKILL.md）"},
]


class ApiError(Exception):
    """带 HTTP 状态码的 API 错误"""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = int(status)


# ── 内容读取（概念卡 / 题库 / 资料 / 求职指南） ──

def _parse_concept_markdown(slug: str, text: str) -> Dict[str, Any]:
    """从概念卡 Markdown 解析元数据（标题/主题/难度/关联代码/更新/一句话摘要）"""
    title = slug
    lines = text.splitlines()
    for line in lines:
        if line.startswith("# "):
            title = line[2:].strip()
            break
    topic = difficulty = updated = ""
    code_refs: List[str] = []
    for line in lines:
        if not line.startswith(">"):
            continue
        meta = line.lstrip(">").strip()
        parts = [p.strip() for p in re.split(r"[｜|]", meta) if p.strip()]
        for part in parts:
            if part.startswith("主题"):
                topic = re.sub(r"^主题[:：]\s*", "", part).strip()
            elif part.startswith("难度"):
                difficulty = re.sub(r"^难度[:：]\s*", "", part).strip()
            elif part.startswith("更新"):
                updated = re.sub(r"^更新[:：]\s*", "", part).strip()
            elif part.startswith("关联代码"):
                code_refs = re.findall(r"`([^`]+)`", part)
        break
    summary = ""
    try:
        idx = lines.index("## 一句话")
        buf: List[str] = []
        for line in lines[idx + 1:]:
            if line.startswith("## "):
                break
            s = line.strip()
            if s:
                buf.append(s)
        summary = " ".join(buf)
    except ValueError:
        pass
    # 摘要用于卡片纯文本展示：去掉行内 Markdown 记号，避免出现字面 ** 与反引号
    summary = summary.replace("**", "").replace("`", "")
    if len(summary) > 220:
        summary = summary[:219].rstrip() + "…"
    return {
        "slug": slug,
        "title": title,
        "topic": topic,
        "difficulty": difficulty,
        "updated": updated,
        "code_refs": code_refs,
        "summary": summary,
    }


def _concept_order(slugs: List[str]) -> List[str]:
    known = [s for s in CONCEPT_ORDER if s in slugs]
    extra = [s for s in slugs if s not in CONCEPT_ORDER]
    return known + sorted(extra)


def list_concepts(include_markdown: bool = False) -> List[Dict[str, Any]]:
    """读取 content/concepts/*.md（按教学顺序排列）"""
    base = Path(CONTENT_DIR) / "concepts"
    if not base.is_dir():
        return []
    raw: Dict[str, str] = {}
    for path in sorted(base.glob("*.md")):
        try:
            raw[path.stem] = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    result: List[Dict[str, Any]] = []
    for slug in _concept_order(list(raw)):
        text = raw[slug]
        item = _parse_concept_markdown(slug, text)
        if include_markdown:
            item["markdown"] = text
        result.append(item)
    return result


def get_concept(slug: str) -> Dict[str, Any]:
    """读取单张概念卡（slug 只允许安全字符，防路径穿越）"""
    slug = str(slug or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", slug):
        raise ApiError(400, "非法概念卡标识")
    path = (Path(CONTENT_DIR) / "concepts" / f"{slug}.md").resolve()
    base = (Path(CONTENT_DIR) / "concepts").resolve()
    try:
        path.relative_to(base)
    except ValueError:
        raise ApiError(400, "非法概念卡标识")
    if not path.is_file():
        raise ApiError(404, f"未找到概念卡: {slug}")
    text = path.read_text(encoding="utf-8", errors="replace")
    item = _parse_concept_markdown(slug, text)
    item["markdown"] = text
    return item


def load_quiz() -> Dict[str, Any]:
    """读取 content/quiz/*.json 并附上概念卡标题"""
    concepts = {c["slug"]: c["title"] for c in list_concepts()}
    groups: List[Dict[str, Any]] = []
    total = 0
    base = Path(CONTENT_DIR) / "quiz"
    if base.is_dir():
        for path in sorted(base.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                logger.warning("题库读取失败 %s: %s", path.name, e)
                continue
            if not isinstance(data, list):
                continue
            title = QUIZ_GROUP_TITLES.get(path.stem, path.stem)
            groups.append({"file": path.name, "id": path.stem, "title": title, "questions": data})
            total += len(data)
    return {"groups": groups, "total": total, "concepts": concepts}


def load_sources() -> List[Dict[str, Any]]:
    path = Path(CONTENT_DIR) / "sources.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def load_career_guide() -> str:
    path = Path(CONTENT_DIR) / "career" / "interview-guide.md"
    if not path.is_file():
        raise ApiError(404, "尚未添加求职指南（content/career/interview-guide.md）")
    return path.read_text(encoding="utf-8", errors="replace")


# ── 源码片段 ──

def read_code_snippet(path: str, start: int = 1, end: Optional[int] = None,
                      max_lines: int = 240) -> Dict[str, Any]:
    """读取仓库内文本文件片段（仅相对路径、限定扩展名与大小、真实路径边界校验）"""
    rel = str(path or "").replace("\\", "/").strip()
    if not rel:
        raise ApiError(400, "缺少 path 参数")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel) or ".." in rel.split("/"):
        raise ApiError(400, "非法路径")
    root = Path(REPO_ROOT).resolve()
    target = (root / rel).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise ApiError(400, "路径越界")
    if not target.is_file():
        raise ApiError(404, f"文件不存在: {rel}")
    if target.suffix.lower() not in TEXT_FILE_EXTS:
        raise ApiError(400, "该文件类型不支持在线预览")
    try:
        if target.stat().st_size > MAX_CODE_BYTES:
            raise ApiError(400, "文件过大，请直接在本地打开")
        text = target.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise ApiError(500, f"读取文件失败: {e}")
    lines = text.splitlines()
    total = len(lines)
    try:
        s = int(start or 1)
    except (TypeError, ValueError):
        s = 1
    s = max(1, min(s, max(1, total)))
    if end is not None:
        try:
            e = int(end)
        except (TypeError, ValueError):
            e = None
    else:
        e = None
    if e is None:
        e = min(total, s + max(1, max_lines) - 1)
    e = max(s, min(e, total))
    return {
        "path": rel,
        "start": s,
        "end": e,
        "total_lines": total,
        "truncated": (s > 1) or (e < total),
        "content": "\n".join(lines[s - 1:e]),
    }


# ── WebApp（无状态；仅保存当前实验任务） ──

class WebApp:
    """网页 API 逻辑容器；测试可直接构造并调用 api_get / api_start_run"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job: Optional[Dict[str, str]] = None

    # 基础信息
    def api_overview(self) -> Dict[str, Any]:
        from . import __version__
        from .agent import trace as trace_mod

        concepts = list_concepts()
        quiz = load_quiz()
        sources = load_sources()
        try:
            runs_total = len(trace_mod.list_runs(limit=200))
        except Exception:
            runs_total = 0
        try:
            from .skills import list_skills
            skills_total = len(list_skills())
        except Exception:
            skills_total = 0
        suites_total = len(list(Path(EVALS_DIR).glob("*.json"))) if Path(EVALS_DIR).is_dir() else 0
        has_career = (Path(CONTENT_DIR) / "career" / "interview-guide.md").is_file()
        return {
            "project": {
                "name": "lank",
                "version": str(__version__),
                "root": str(REPO_ROOT),
                "has_career": has_career,
            },
            "stats": {
                "concepts": len(concepts),
                "questions": quiz.get("total", 0),
                "sources": len(sources),
                "runs": runs_total,
                "suites": suites_total,
                "skills": skills_total,
            },
            "concepts": concepts,
            "stages": LEARNING_STAGES,
            "commands": QUICK_COMMANDS,
        }

    # 任务轨迹
    def api_runs_list(self, limit: int = 30) -> Dict[str, Any]:
        from .agent import trace as trace_mod
        limit = max(1, min(int(limit or 30), 100))
        runs = trace_mod.list_runs(limit=limit)
        with self._lock:
            job = dict(self._job) if self._job else None
        return {"runs": runs, "job": job, "runs_dir": str(trace_mod.RUNS_DIR)}

    def api_run_detail(self, run_id: str) -> Dict[str, Any]:
        from .agent import trace as trace_mod
        from .agent import checkpoint as cp

        run_id = str(run_id or "").strip()
        if not run_id or "/" in run_id or "\\" in run_id or ".." in run_id:
            raise ApiError(400, "非法任务 id")
        try:
            events = trace_mod.load_run(run_id)
        except FileNotFoundError:
            raise ApiError(404, f"未找到任务轨迹: {run_id}")
        formatted = []
        for ev in events:
            item = dict(ev)
            etype = str(ev.get("type", "?"))
            try:
                line = trace_mod.format_event(ev)
            except Exception:
                line = etype
            # format_event 返回 "时间 [阶段] 类型 详情"；网页已单独渲染时间/阶段/类型，
            # 这里只保留详情部分，避免列重复
            marker = "] " + etype
            idx = line.find(marker)
            if idx >= 0:
                line = line[idx + len(marker):].strip()
            item["line"] = line
            formatted.append(item)
        summary = trace_mod.summarize_events(events)
        summary["run_id"] = run_id
        state: Optional[Dict[str, Any]] = None
        try:
            raw_state = cp.load_state(run_id)
            if isinstance(raw_state, dict):
                state = {
                    "status": raw_state.get("status", ""),
                    "resumable": bool(cp.is_resumable_state(raw_state)),
                    "resumed_by": raw_state.get("resumed_by", ""),
                    "parent_run_id": raw_state.get("parent_run_id", ""),
                    "aborted_reason": raw_state.get("aborted_reason", ""),
                }
        except Exception:
            state = None
        return {
            "summary": summary,
            "events": formatted,
            "state": state,
            "finished": any(e.get("type") == "run_end" for e in events),
        }

    def api_start_run(self, body: Dict[str, Any]) -> Dict[str, Any]:
        from .agent import trace as trace_mod

        task = str((body or {}).get("task") or "").strip()
        if not task:
            raise ApiError(400, "请填写任务内容")
        if len(task) > 4000:
            raise ApiError(400, "任务过长（上限 4000 字符）")
        model = str((body or {}).get("model") or "").strip()[:80]
        with self._lock:
            if self._job and self._job.get("status") == "running":
                raise ApiError(409, f"已有任务在运行：{self._job.get('run_id')}（完成后再发起）")
            run_id = trace_mod.new_run_id()
            workspace = Path(WORKSPACES_DIR) / run_id
            workspace.mkdir(parents=True, exist_ok=True)
            try:
                path = trace_mod.run_path(run_id)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch(exist_ok=True)
            except Exception:
                pass
            self._job = {
                "run_id": run_id,
                "status": "running",
                "task": task[:200],
                "error": "",
                "workspace": str(workspace),
                "started_at": str(int(time.time())),
            }
        threading.Thread(
            target=self._run_agent_job,
            args=(run_id, task, model, workspace),
            daemon=True,
            name=f"lank-web-{run_id}",
        ).start()
        return {"run_id": run_id, "workspace": str(workspace), "status": "running"}

    def _run_agent_job(self, run_id: str, task: str, model: str, workspace: Path) -> None:
        """后台执行一次任务（独立实验目录；同一时刻仅一个，避免 working_dir_override 竞争）"""
        from .config import working_dir_override

        status, error = "done", ""
        try:
            from .ai_client import AIClient
            from .agent import AgentLoop, AgentCallbacks
            from .agent.interaction import AutoInteraction

            client = AIClient()
            if model:
                try:
                    client.set_model(model)
                except Exception:
                    pass
            loop = AgentLoop(
                client, AgentCallbacks(), interaction=AutoInteraction(),
                record_procedure=False,
            )
            with working_dir_override(str(workspace)):
                result = loop.run(task, run_id=run_id)
            if getattr(result, "success", False):
                status = "done"
            else:
                status = "failed"
                error = str(getattr(result, "response", "") or "")[:500]
        except Exception as e:  # noqa: BLE001 - 后台任务兜底，错误写入任务状态
            logger.exception("网页实验任务执行异常")
            status, error = "failed", f"{type(e).__name__}: {e}"
        finally:
            with self._lock:
                if self._job and self._job.get("run_id") == run_id:
                    self._job["status"] = status
                    self._job["error"] = error

    # 记忆解释
    def api_memory_explain(self, query: str, top_k: Optional[int]) -> Dict[str, Any]:
        from .memory.retriever import explain_retrieval
        from .memory_cli import format_explain_text

        q = str(query or "")[:200]
        k = top_k
        if k is not None:
            k = max(1, min(int(k), 20))
        explain = explain_retrieval(q, k)
        try:
            text = format_explain_text(explain, show=60, full_text=True)
        except Exception:
            text = ""
        return {"explain": explain, "text": text}

    # 评测报告
    def api_eval(self) -> Dict[str, Any]:
        from . import eval_runner

        suites: List[Dict[str, Any]] = []
        roots: List[Path] = []
        try:
            roots = list(eval_runner.evals_roots())
        except Exception:
            roots = [Path(EVALS_DIR)]
        seen = set()
        for root in roots:
            root = Path(root)
            if not root.is_dir():
                continue
            for p in sorted(root.glob("*.json")):
                try:
                    data = eval_runner.load_suite(p)
                except Exception:
                    continue
                name = str(data.get("name") or p.stem)
                if name in seen:
                    continue
                seen.add(name)
                tasks = []
                for t in data.get("tasks") or []:
                    tasks.append({
                        "id": str(t.get("id", "")),
                        "prompt": str(t.get("prompt", ""))[:160],
                        "assertions": len(t.get("assertions") or []),
                    })
                suites.append({"name": name, "file": p.name, "tasks": tasks, "task_count": len(tasks)})

        reports: List[Dict[str, Any]] = []
        rdir = Path(eval_runner.EVAL_REPORTS_DIR)
        if rdir.is_dir():
            for p in sorted(rdir.glob("*.jsonl")):
                rows: List[Dict[str, Any]] = []
                try:
                    with open(p, "r", encoding="utf-8", errors="replace") as fh:
                        for line in fh:
                            line = line.strip()
                            if not line:
                                continue
                            try:
                                obj = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if isinstance(obj, dict):
                                rows.append(obj)
                except OSError:
                    continue
                if not rows:
                    continue
                latest = rows[-1]
                prev = rows[-2] if len(rows) > 1 else None
                compare = None
                if prev is not None:
                    try:
                        compare = eval_runner.compare_reports(prev, latest)
                    except Exception:
                        compare = None
                reports.append({
                    "suite": str(latest.get("suite") or p.stem),
                    "latest": latest,
                    "compare": compare,
                    "history_count": len(rows),
                })
        return {"suites": suites, "reports": reports}

    # 项目搭建路线与代码练习
    def api_course(self) -> Dict[str, Any]:
        from . import __version__
        from . import course as course_mod

        data = course_mod.load_course_summary()
        data["lank"] = {"name": "lank", "version": str(__version__), "root": str(REPO_ROOT)}
        data["project"]["lank_version"] = str(__version__)
        return data

    def api_course_step(self, step_id: str) -> Dict[str, Any]:
        from . import course as course_mod

        try:
            return course_mod.get_step_detail(step_id)
        except KeyError:
            raise ApiError(404, f"未找到步骤: {step_id}")

    # 兼容旧命名
    api_course_level = api_course_step

    def api_course_scaffold(self, path: str) -> Dict[str, Any]:
        from . import course as course_mod

        try:
            return course_mod.get_scaffold_file(path)
        except KeyError:
            raise ApiError(404, f"未找到骨架文件: {path}")

    def api_exercise_solution(self, exercise_id: str) -> Dict[str, Any]:
        from . import course as course_mod

        try:
            ex = course_mod.get_exercise(exercise_id)
        except KeyError:
            raise ApiError(404, f"未找到代码练习: {exercise_id}")
        return {"id": exercise_id, "title": ex.get("title", ""), "solution": ex.get("solution", "")}

    def api_run_code(self, body: Dict[str, Any]) -> Dict[str, Any]:
        from . import course as course_mod

        ex_id = str((body or {}).get("exercise_id") or "").strip()
        if not ex_id:
            raise ApiError(400, "缺少 exercise_id")
        code = (body or {}).get("code")
        if not isinstance(code, str):
            raise ApiError(400, "code 必须是字符串")
        files = (body or {}).get("files")
        try:
            return course_mod.run_exercise(ex_id, code, files=files)
        except KeyError:
            raise ApiError(404, f"未找到代码练习: {ex_id}")
        except ValueError as e:
            raise ApiError(400, str(e))

    def api_export_project(self, files: Any) -> bytes:
        from . import course as course_mod

        try:
            return course_mod.export_project(files)
        except ValueError as e:
            raise ApiError(400, str(e))

    # 路由
    def api_get(self, path: str, query: Dict[str, List[str]]) -> Any:
        def first(name: str, default: str = "") -> str:
            vals = query.get(name)
            return vals[0] if vals else default

        if path == "/api/overview":
            return self.api_overview()
        if path == "/api/concepts":
            return {"concepts": list_concepts(), "total": len(list_concepts())}
        if path.startswith("/api/concepts/"):
            slug = unquote(path[len("/api/concepts/"):]).strip("/")
            return get_concept(slug)
        if path == "/api/quiz":
            return load_quiz()
        if path == "/api/sources":
            return {"sources": load_sources()}
        if path == "/api/career":
            return {"markdown": load_career_guide()}
        if path == "/api/code":
            start_raw = first("start", "1")
            end_raw = first("end", "")
            try:
                start = int(start_raw or 1)
            except ValueError:
                start = 1
            end: Optional[int] = None
            if end_raw:
                try:
                    end = int(end_raw)
                except ValueError:
                    end = None
            return read_code_snippet(first("path"), start=start, end=end)
        if path == "/api/runs":
            try:
                limit = int(first("limit", "30") or 30)
            except ValueError:
                limit = 30
            return self.api_runs_list(limit=limit)
        if path.startswith("/api/runs/"):
            run_id = unquote(path[len("/api/runs/"):]).strip("/")
            return self.api_run_detail(run_id)
        if path == "/api/memory/explain":
            top_k_raw = first("top_k", "")
            top_k: Optional[int] = None
            if top_k_raw:
                try:
                    top_k = int(top_k_raw)
                except ValueError:
                    raise ApiError(400, "top_k 必须是整数")
            return self.api_memory_explain(first("q", ""), top_k)
        if path == "/api/eval/reports":
            return self.api_eval()
        if path == "/api/course":
            return self.api_course()
        if path.startswith("/api/course/steps/"):
            step_id = unquote(path[len("/api/course/steps/"):]).strip("/")
            return self.api_course_step(step_id)
        if path.startswith("/api/course/levels/"):
            # 兼容旧路径
            step_id = unquote(path[len("/api/course/levels/"):]).strip("/")
            return self.api_course_step(step_id)
        if path == "/api/course/scaffold":
            return self.api_course_scaffold(first("path"))
        if path.startswith("/api/exercises/") and path.endswith("/solution"):
            ex_id = unquote(path[len("/api/exercises/"):-len("/solution")]).strip("/")
            return self.api_exercise_solution(ex_id)
        raise ApiError(404, f"未知接口: {path}")

    def api_post(self, path: str, body: Dict[str, Any]) -> Tuple[int, Any]:
        if path == "/api/runs/start":
            return 202, self.api_start_run(body)
        if path == "/api/code/run":
            return 200, self.api_run_code(body)
        raise ApiError(404, f"未知接口: {path}")


# ── HTTP Handler ──

class WebHandler(BaseHTTPRequestHandler):
    """静态资源 + JSON API；app 由 create_server 注入"""

    app: WebApp
    protocol_version = "HTTP/1.1"
    server_version = "lank-web"

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003
        logger.debug("web " + fmt, *args)

    def _send(self, status: int, body: bytes, content_type: str,
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        if path.startswith("/api/"):
            query = parse_qs(parsed.query)
            try:
                data = self.app.api_get(path, query)
                self._json(200, data)
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except FileNotFoundError as e:
                self._json(404, {"error": str(e)})
            except ValueError as e:
                self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                logger.exception("web API 异常: %s", path)
                self._json(500, {"error": f"服务器内部错误: {e}"})
            return
        self._serve_static(path)

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        if not path.startswith("/api/"):
            self._json(404, {"error": "未找到接口"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length < 0 or length > MAX_BODY_BYTES:
            self._json(413, {"error": "请求体过大"})
            return
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"error": "请求体不是合法 JSON"})
            return
        if not isinstance(body, dict):
            self._json(400, {"error": "请求体必须是 JSON 对象"})
            return
        if path == "/api/project/export":
            try:
                blob = self.app.api_export_project(body.get("files"))
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                logger.exception("web 导出项目异常")
                self._json(500, {"error": f"服务器内部错误: {e}"})
            else:
                self._send(200, blob, "application/zip", {
                    "Content-Disposition": 'attachment; filename="mini-lank.zip"',
                })
            return
        try:
            status, data = self.app.api_post(path, body)
            self._json(status, data)
        except ApiError as e:
            self._json(e.status, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            logger.exception("web POST 异常: %s", path)
            self._json(500, {"error": f"服务器内部错误: {e}"})

    def _serve_static(self, path: str) -> None:
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if ".." in rel.split("/") or "\\" in rel:
            self._json(404, {"error": "未找到页面"})
            return
        base = Path(WEB_DIR).resolve()
        target = (base / rel).resolve()
        try:
            target.relative_to(base)
        except ValueError:
            self._json(404, {"error": "未找到页面"})
            return
        if not target.is_file():
            self._json(404, {"error": f"未找到静态文件: {rel}"})
            return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        try:
            data = target.read_bytes()
        except OSError as e:
            self._json(500, {"error": f"读取静态文件失败: {e}"})
            return
        self._send(200, data, ctype)


def make_handler(app: Optional[WebApp] = None):
    """生成绑定到指定 app 的 Handler 类（便于测试/多实例）"""
    app_obj = app or WebApp()

    class _BoundHandler(WebHandler):
        pass

    _BoundHandler.app = app_obj
    return _BoundHandler


def create_server(host: str = "127.0.0.1", port: int = 8765,
                  app: Optional[WebApp] = None) -> ThreadingHTTPServer:
    """创建多线程 HTTP 服务（port=0 时由系统分配，测试用）"""
    handler = make_handler(app)
    server = ThreadingHTTPServer((host, int(port)), handler)
    server.daemon_threads = True
    return server


WEB_USAGE = """用法: lank web [--host 127.0.0.1] [--port 8765] [--no-open]

  --host HOST   监听地址（默认 127.0.0.1，仅本机可访问）
  --port PORT   监听端口（默认 8765；0 表示由系统分配）
  --no-open     启动后不自动打开浏览器

网页内容：从零搭建 mini-lank（项目搭建路线）/ 概念卡 / 八股自测 / 任务轨迹（回放+发起实验任务）/ 记忆解释 / 评测报告 / 求职指南
数据来源：仓库 content/、~/.lank/runs/、~/.lank/evals/、/api/code 只读仓库源码
隔离说明：网页发起的任务在 ~/.lank/web_workspaces/<run_id>/ 运行，不改用户工作目录
"""


def run_web_command(args: Optional[List[str]] = None) -> int:
    """处理 `lank web` 命令，返回退出码（阻塞直到 Ctrl+C）"""
    args = list(args or [])
    host = "127.0.0.1"
    port = 8765
    open_browser = True
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-h", "--help"):
            print(WEB_USAGE)
            return 0
        if a == "--no-open":
            open_browser = False
            i += 1
        elif a == "--host":
            if i + 1 >= len(args):
                print("--host 需要一个地址参数\n" + WEB_USAGE)
                return 2
            host = args[i + 1]
            i += 2
        elif a.startswith("--host="):
            host = a.split("=", 1)[1]
            i += 1
        elif a == "--port":
            if i + 1 >= len(args):
                print("--port 需要一个端口参数\n" + WEB_USAGE)
                return 2
            try:
                port = int(args[i + 1])
            except ValueError:
                print("--port 必须是整数\n" + WEB_USAGE)
                return 2
            i += 2
        elif a.startswith("--port="):
            try:
                port = int(a.split("=", 1)[1])
            except ValueError:
                print("--port 必须是整数\n" + WEB_USAGE)
                return 2
            i += 1
        else:
            print(f"未知参数: {a}\n{WEB_USAGE}")
            return 2

    if not (0 <= port <= 65535):
        print("端口范围应为 0~65535")
        return 2

    try:
        server = create_server(host, port, WebApp())
    except OSError as e:
        print(f"启动失败（端口被占用或无权限）: {e}")
        return 1
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    print("=" * 60)
    print("  LANK 学习中心已启动")
    print(f"  地址: {url}")
    print("  说明: 浏览概念卡 / 八股自测 / 任务轨迹 / 记忆解释 / 评测报告 / 求职指南")
    print("  停止: Ctrl+C")
    print("=" * 60)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止 LANK 学习中心")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":  # python -m lank.web_server
    import sys
    raise SystemExit(run_web_command(sys.argv[1:]))
