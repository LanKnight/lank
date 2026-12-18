"""
tools/subagent_tools.py - Subagent 工具（独立上下文执行子任务，只回传摘要）

教学点（多智能体 / 上下文隔离）：
  - 子智能体只看到 task 文本，不共享父对话历史；返回给父智能体的只有摘要 + 轻量统计
  - 禁止递归委派（工具集排除 subagent，另有 subagent_max_depth 深度护栏）
  - 工具权限沿父级 Interaction 审批；预算/用量仍计入父任务（共享 AIClient 与 RunBudget）
  - trace 写 subagent_start / subagent_end（含耗时、tokens 增量、摘要预览）
"""

import time
from contextvars import ContextVar

from ..config import get_config
from ..logs import get_logger
from . import register_tool
from .errors import ToolError

logger = get_logger("tools.subagent")

_subagent_depth: ContextVar[int] = ContextVar("lank_subagent_depth", default=0)

# 子智能体不暴露的父级控制工具（防递归委派 / 防子任务等待用户 / 防自己提交计划与审核）
_EXCLUDED_FOR_SUBAGENT = frozenset({
    "subagent", "submit_plan", "get_plan", "step_done", "submit_review", "ask_user",
})
_MAX_TASK_CHARS = 8000


def _emit_trace(event_type: str, data: dict) -> None:
    try:
        from ..agent.trace import emit_event
        emit_event(event_type, data)
    except Exception:
        pass


def _config_int(key: str, default: int) -> int:
    try:
        return int(get_config(key, default))
    except (TypeError, ValueError):
        return default


def subagent(task: str) -> str:
    """启动一个独立上下文的子智能体完成子任务，只返回摘要"""
    if not bool(get_config("subagent_enabled", True)):
        raise ToolError(
            "subagent 已在配置中关闭（subagent_enabled=false）",
            code="subagent_disabled",
            hint="设置 subagent_enabled=true 后重试",
        )
    task = str(task or "").strip()
    if not task:
        raise ToolError(
            "子任务内容不能为空",
            code="invalid_arguments",
            hint="task 需要自包含背景、目标与期望输出",
        )
    if len(task) > _MAX_TASK_CHARS:
        task = task[:_MAX_TASK_CHARS] + "\n...(子任务过长已截断)"

    depth = int(_subagent_depth.get())
    max_depth = max(0, _config_int("subagent_max_depth", 1))
    if depth >= max_depth:
        raise ToolError(
            f"子智能体嵌套深度已达上限（{max_depth}），禁止递归委派",
            code="subagent_depth_exceeded",
            hint="由父智能体汇总子任务结果，不要层层嵌套",
        )

    from ..agent.context import get_current_loop
    loop = get_current_loop()
    if loop is None or getattr(loop, "client", None) is None:
        raise ToolError(
            "subagent 需要运行在 AgentLoop 中（缺少当前循环/客户端）",
            code="subagent_unavailable",
            hint="请通过 lank run / lank ai / 测试中的 current_loop 上下文调用",
        )
    client = loop.client
    interaction = getattr(loop, "interaction", None)
    confirm_tool = getattr(interaction, "confirm_tool", None)

    from ..agent.prompts import get_subagent_prompt
    from ..agent.toolset import exec_phase_tools
    tool_names = [n for n in exec_phase_tools() if n not in _EXCLUDED_FOR_SUBAGENT]
    system_prompt = get_subagent_prompt()
    messages = [{"role": "user", "content": task}]

    tokens_before = int(getattr(client, "total_tokens", 0) or 0)
    started = time.time()
    _emit_trace("subagent_start", {
        "task": task[:500],
        "depth": depth,
        "tools_available": len(tool_names),
    })
    token = _subagent_depth.set(depth + 1)
    try:
        ok, summary, _ = client.chat(
            messages=messages,
            stream=False,
            on_tool_call=None,
            on_text=None,
            system_prompt=system_prompt,
            tool_names=tool_names,
            confirm_tool=confirm_tool,
        )
    except Exception as e:
        duration = int((time.time() - started) * 1000)
        _emit_trace("subagent_end", {
            "ok": False, "error": str(e)[:200], "duration_ms": duration,
            "depth": depth, "tokens_used": 0,
        })
        raise ToolError(
            f"子智能体执行异常: {e}",
            code="subagent_failed",
            hint="检查模型客户端或缩小/明确子任务",
        ) from e
    finally:
        _subagent_depth.reset(token)

    duration = int((time.time() - started) * 1000)
    tokens_after = int(getattr(client, "total_tokens", 0) or 0)
    tokens_used = max(0, tokens_after - tokens_before)
    if not ok:
        _emit_trace("subagent_end", {
            "ok": False, "error": str(summary)[:200], "duration_ms": duration,
            "depth": depth, "tokens_used": tokens_used,
        })
        raise ToolError(
            f"子智能体执行失败: {summary}",
            code="subagent_failed",
            hint="子任务可能超出预算/遇到工具或模型错误；可缩小任务后重试",
        )
    summary = str(summary or "").strip()
    max_chars = max(100, _config_int("subagent_result_max_chars", 2000))
    truncated = len(summary) > max_chars
    if truncated:
        summary = summary[: max_chars - 10].rstrip() + "\n...(摘要已截断)"
    _emit_trace("subagent_end", {
        "ok": True,
        "summary_preview": summary[:300],
        "summary_chars": len(summary),
        "truncated": truncated,
        "duration_ms": duration,
        "depth": depth,
        "tokens_used": tokens_used,
        "tools_available": len(tool_names),
    })
    return (
        f"子智能体结果（独立上下文，仅摘要）:\n{summary}\n\n"
        f"[统计] 工具可用 {len(tool_names)} 个 · tokens +{tokens_used} · 耗时 {duration}ms"
    )


register_tool(
    name="subagent",
    description=(
        "启动独立上下文的子智能体完成子任务（只看到 task、不共享父对话，仅返回摘要）；"
        "适合大量检索/分析等需要隔离上下文的任务，task 必须自包含背景与期望输出"
    ),
    func=subagent,
    parameters=[
        {"name": "task", "type": "string", "description": "自包含的子任务说明（背景、目标、期望输出格式）"},
    ],
    category="agent",
    danger_level=1,
    approval="none",
    untrusted_output=True,
)
