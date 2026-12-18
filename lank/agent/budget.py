"""
agent/budget.py - 任务级预算与超时护栏（token / 墙钟时间）

设计目标：Agent 多步循环容易在高成本任务上失控（token 无界增长、卡死）。
  - `RunBudget`：记录一次 run 的 token 用量（客户端累计差值）与耗时，判断是否超限
  - ContextVar 活动预算：AIClient 在每次发请求前检查；超限抛 BudgetExceeded，
    由 chat/complete 捕获并返回友好消息（不发请求、不抛给上层）
  - AgentLoop 在阶段边界与步骤之间检查；超限发 trace `run_aborted` 并保留已完成步骤汇总

配置（0 表示不限制）：
  run_max_tokens      单任务 token 上限（默认 200000）
  run_timeout_seconds 单任务墙钟超时秒数（默认 1800）
"""

import time
from contextvars import ContextVar
from typing import Any, Dict, Optional

from ..logs import get_logger

logger = get_logger("agent.budget")

_active_budget: ContextVar[Optional["RunBudget"]] = ContextVar(
    "lank_active_budget", default=None,
)


class BudgetExceeded(RuntimeError):
    """任务级预算/超时触发（在发新请求前抛出，由 AIClient 转为失败消息）"""

    def __init__(self, reason: str, message: str = ""):
        self.reason = reason
        super().__init__(message or f"任务预算超限: {reason}")


class RunBudget:
    """一次 run 的 token / 时间预算"""

    def __init__(self, client: Any = None, max_tokens: int = 0,
                 timeout_seconds: float = 0.0,
                 started_wall: Optional[float] = None):
        self.client = client
        self.max_tokens = max(0, int(max_tokens or 0))
        self.timeout_seconds = max(0.0, float(timeout_seconds or 0.0))
        self.started_wall = float(started_wall) if started_wall is not None else time.time()
        self._baseline_tokens = self._current_tokens()

    def _current_tokens(self) -> int:
        if self.client is None:
            return 0
        return int(getattr(self.client, "total_tokens", 0) or 0)

    def used_tokens(self) -> int:
        """本次 run 已消耗的 token（客户端累计值相对 run 开始时的增量）"""
        return max(0, self._current_tokens() - self._baseline_tokens)

    def elapsed_seconds(self) -> float:
        return max(0.0, time.time() - self.started_wall)

    def exceeded(self) -> Optional[str]:
        """返回超限原因: "max_tokens" / "timeout" / None"""
        if self.max_tokens > 0 and self.used_tokens() >= self.max_tokens:
            return "max_tokens"
        if self.timeout_seconds > 0 and self.elapsed_seconds() >= self.timeout_seconds:
            return "timeout"
        return None

    def reason_text(self, reason: Optional[str] = None) -> str:
        """面向用户的中止说明（带用量/上限）"""
        reason = reason or self.exceeded()
        if reason == "max_tokens":
            return (
                f"任务已中止：达到 token 预算上限"
                f"（已用 {self.used_tokens()} / 上限 {self.max_tokens}）"
            )
        if reason == "timeout":
            return (
                f"任务已中止：运行超时"
                f"（已用 {self.elapsed_seconds():.1f}s / 上限 {self.timeout_seconds:.1f}s）"
            )
        return "任务预算未超限"

    def snapshot_data(self, reason: Optional[str] = None) -> Dict[str, Any]:
        """写入 trace run_aborted 事件的数据"""
        return {
            "reason": reason or self.exceeded() or "",
            "used_tokens": self.used_tokens(),
            "max_tokens": self.max_tokens,
            "elapsed_s": round(self.elapsed_seconds(), 2),
            "timeout_s": self.timeout_seconds,
        }


def set_active_budget(budget: Optional[RunBudget]):
    return _active_budget.set(budget)


def reset_active_budget(token) -> None:
    try:
        _active_budget.reset(token)
    except Exception:
        pass


def get_active_budget() -> Optional[RunBudget]:
    return _active_budget.get()


def check_budget_or_raise() -> Optional[RunBudget]:
    """当前有活动预算且已超限时抛 BudgetExceeded；否则返回当前预算（可能 None）"""
    budget = _active_budget.get()
    if budget is None:
        return None
    reason = budget.exceeded()
    if reason:
        raise BudgetExceeded(reason, budget.reason_text(reason))
    return budget
