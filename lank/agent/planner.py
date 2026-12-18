"""
agent/planner.py - PLAN 阶段（design.md §5.1-§5.2）

分类 + 规划合并实现：
  - 模型能直接回答 → 流式输出纯文本（不进框架）
  - 模型调用 submit_plan → 工具循环中执行 → 解析为 Plan
零额外往返，利用原生 function calling 保证结构化输出。
"""

from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import get_config, get_int
from ..logs import get_logger
from .context import get_current_loop
from .prompts import get_plan_prompt
from .toolset import PLAN_PHASE_TOOLS
from .types import Plan

logger = get_logger("agent.planner")


def _trim_history(
    history: Optional[List[Dict[str, Any]]],
    max_messages: int = 20,
    max_chars: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """按条数 + 字符预算裁剪历史（保留最近的消息，至少保留最后一条）

    只按条数裁剪挡不住单条超长消息（粘贴的大段文本、工具回显），多轮对话
    每轮重发整段历史会线性放大 token；从最新往回取直到字符预算用尽。
    """
    if not history:
        return []
    if max_chars is None:
        max_chars = get_int("planner_history_chars", 8000)
    picked: List[Dict[str, Any]] = []
    total = 0
    for msg in reversed(list(history)[-max_messages:]):
        content = msg.get("content") or ""
        if not isinstance(content, str):
            content = str(content)
        if picked and max_chars > 0 and total + len(content) > max_chars:
            break
        picked.append(msg)
        total += len(content)
    picked.reverse()
    return picked


class Planner:
    """任务规划器：一次调用完成分类 + 规划（流式）"""

    def __init__(self, client, memory_text: str = "", on_text: Optional[Callable] = None,
                 on_tool_call: Optional[Callable] = None,
                 confirm_tool: Optional[Callable] = None):
        self.client = client
        self.memory_text = memory_text
        self.on_text = on_text
        self.on_tool_call = on_tool_call
        self.confirm_tool = confirm_tool

    def plan_or_answer(self, user_input: str,
                       history: Optional[List[Dict[str, Any]]] = None) -> Tuple[bool, str, Optional[Plan]]:
        """分类 + 规划

        Args:
            user_input: 当前用户输入
            history: 之前的对话历史（user/assistant 交替，让模型理解上下文）

        Returns:
            (success, answer_or_error, plan)
            - plan 为 None 时，answer 是直接回答（简单问答，已流式输出）
            - plan 非 None 时，进入 PLAN 阶段
        """
        max_steps = get_int("max_plan_steps", 10)
        plan_prompt = get_plan_prompt(max_steps)
        prompt = plan_prompt
        if self.memory_text:
            prompt += "\n\n" + self.memory_text

        messages = _trim_history(history)
        messages.append({"role": "user", "content": user_input})
        try:
            success, content, _ = self.client.chat(
                messages=messages,
                stream=True,
                on_tool_call=self.on_tool_call,  # 规划阶段危险工具同样走确认
                on_text=self.on_text,
                system_prompt=prompt,  # PLAN_PROMPT + 记忆（工具 schema 由 API 原生下发）
                tool_names=list(PLAN_PHASE_TOOLS),
                confirm_tool=self.confirm_tool,
            )
        except Exception as e:
            logger.exception("规划请求失败")
            return False, f"❌ 规划请求失败: {e}", None

        if not success:
            return False, content or "❌ 规划请求失败", None

        # ── 检查是否通过 submit_plan 提交了计划（工具循环已执行） ──
        loop = get_current_loop()
        if loop is not None and loop._pending_plan is not None:
            plan = loop._pending_plan
            loop._pending_plan = None
            logger.info("进入 PLAN 阶段: %s", plan.goal)
            return True, "", plan

        # ── 纯文本直接回答（已流式输出） ──
        return True, (content or "").strip(), None
