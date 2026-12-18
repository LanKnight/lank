"""
resilience.py - 韧性组件：熔断器 / 速率限制器 / 配额异常（纯标准库）

用于模型 API 接入层（AIClient）：
  - CircuitBreaker：同一模型连续失败达阈值后打开（快速失败），冷却后 half-open
    允许一次探测；成功恢复 closed，失败重新打开
  - RateLimiter：滑动窗口内的请求次数上限（本地限流），超限抛 RateLimitExceeded
  - QuotaExceeded：每日 token 配额耗尽（AIClient 按 stats.json 当日 tokens 检查）

说明：当前熔断/限流按 AIClient 进程内实例生效；时间函数可注入，便于离线单测。
"""

import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, Optional


class CircuitOpenError(Exception):
    """熔断器打开：当前不允许发起请求"""

    def __init__(self, name: str, retry_after: float = 0.0):
        self.name = str(name)
        self.retry_after = max(0.0, float(retry_after))
        super().__init__(
            f"服务 {self.name} 处于熔断状态（连续失败过多），"
            f"请 {self.retry_after:.0f}s 后再试"
        )


class RateLimitExceeded(Exception):
    """本地请求速率超过上限"""

    def __init__(self, limit: int, window_seconds: float = 60.0,
                 retry_after: float = 0.0):
        self.limit = int(limit)
        self.window_seconds = float(window_seconds)
        self.retry_after = max(0.0, float(retry_after))
        super().__init__(
            f"达到 API 速率上限（{self.limit} 次/{self.window_seconds:g}s），"
            f"请 {self.retry_after:.0f}s 后再试"
        )


class QuotaExceeded(Exception):
    """每日 token 配额已用尽"""

    def __init__(self, used: int, quota: int):
        self.used = int(used)
        self.quota = int(quota)
        super().__init__(
            f"今日 token 配额已用尽（已用 {self.used:,} / 配额 {self.quota:,}），"
            "请明天再试或调高 api_daily_token_quota"
        )


class CircuitBreaker:
    """三态熔断器（closed / open / half_open），线程安全"""

    def __init__(self, name: str = "api", failure_threshold: int = 5,
                 cooldown_seconds: float = 60.0,
                 clock: Optional[Callable[[], float]] = None):
        self.name = str(name)
        self.failure_threshold = max(0, int(failure_threshold))  # <=0 禁用熔断
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self.state = "closed"
        self.failures = 0
        self.opened_at = 0.0
        self._probe_inflight = False

    def _now(self) -> float:
        return float(self._clock())

    def allow(self) -> bool:
        """是否允许发起一次请求（half_open 只放行一个探测请求）"""
        with self._lock:
            if self.failure_threshold <= 0:
                return True
            if self.state == "closed":
                return True
            if self.state == "open":
                if self._now() - self.opened_at >= self.cooldown_seconds:
                    self.state = "half_open"
                    self._probe_inflight = True
                    return True
                return False
            # half_open：只允许一个在途探测
            if self._probe_inflight:
                return False
            self._probe_inflight = True
            return True

    def record_success(self) -> None:
        with self._lock:
            self.state = "closed"
            self.failures = 0
            self.opened_at = 0.0
            self._probe_inflight = False

    def record_failure(self) -> None:
        with self._lock:
            if self.failure_threshold <= 0:
                return
            now = self._now()
            if self.state == "half_open":
                self.state = "open"
                self.opened_at = now
                self.failures = self.failure_threshold
                self._probe_inflight = False
                return
            if self.state == "open":
                # 已打开：不延长冷却窗口，避免持续请求让服务永远无法探测恢复
                self._probe_inflight = False
                return
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.state = "open"
                self.opened_at = now
                self._probe_inflight = False

    def remaining_cooldown(self) -> float:
        with self._lock:
            if self.state != "open":
                return 0.0
            return max(0.0, self.cooldown_seconds - (self._now() - self.opened_at))

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": self.name,
                "state": self.state,
                "failures": self.failures,
                "failure_threshold": self.failure_threshold,
                "cooldown_seconds": self.cooldown_seconds,
                "remaining_s": (
                    max(0.0, self.cooldown_seconds - (self._now() - self.opened_at))
                    if self.state == "open" else 0.0
                ),
            }


class RateLimiter:
    """滑动窗口速率限制器（limit<=0 表示禁用）"""

    def __init__(self, limit: int = 0, window_seconds: float = 60.0,
                 clock: Optional[Callable[[], float]] = None):
        self.limit = max(0, int(limit))
        self.window = max(1e-6, float(window_seconds))
        self._clock = clock or time.time
        self._timestamps: Deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """记录一次请求；超出窗口上限时抛 RateLimitExceeded（不阻塞等待）"""
        if self.limit <= 0:
            return
        with self._lock:
            now = float(self._clock())
            cutoff = now - self.window
            while self._timestamps and self._timestamps[0] <= cutoff:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.limit:
                oldest = self._timestamps[0]
                retry_after = max(0.0, self.window - (now - oldest))
                raise RateLimitExceeded(self.limit, self.window, retry_after)
            self._timestamps.append(now)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {"limit": self.limit, "window_seconds": self.window,
                    "used_in_window": len(self._timestamps)}
