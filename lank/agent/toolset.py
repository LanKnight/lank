"""
agent/toolset.py - 各阶段工具集裁剪

每次请求都携带全部工具 schema（23 个 / 约 6k 字符 JSON）是一笔固定开销；
而且给审核阶段下发文件/命令工具还会诱导模型越权操作。这里按 ReAct 阶段
声明各自需要的最小工具集：

  - PLAN  ：只允许提交计划 / 向用户提问（不执行实际操作）
  - ACT   ：执行类工具 + step_done + ask_user（排除计划/审核控制工具）
  - REVIEW：只允许提交审核判定 submit_review
"""

from typing import Tuple

from ..tools import get_tool_names

PLAN_PHASE_TOOLS: Tuple[str, ...] = ("submit_plan", "ask_user")
REVIEW_PHASE_TOOLS: Tuple[str, ...] = ("submit_review",)
# 计划/审核阶段专用的控制类工具，执行阶段不下发
_EXEC_EXCLUDED = frozenset({"submit_plan", "submit_review", "get_plan"})


def exec_phase_tools() -> Tuple[str, ...]:
    """执行阶段可用工具：全部工具中排除计划/审核控制类工具"""
    return tuple(n for n in get_tool_names() if n not in _EXEC_EXCLUDED)
