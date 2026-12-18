"""
agent/interaction.py - 可插拔人机交互层（HITL：计划确认 / 工具审批 / 提问 / 终审）

把「要不要问用户、怎么问」从 UI 回调中抽出来：
  - 现有 TUI / CLI / headless 通过 CallbackInteraction 包装 AgentCallbacks（行为不变）
  - 未来网页用 QueuedInteraction：把请求交给 SSE/WebSocket 推送，HTTP 回传 submit(id, answer)
  - 审批结果会写进当前 run 的 trace（approval 事件），形成可回放的审计记录

安全默认：需要确认的工具在没有交互实现时拒绝执行（fail-closed）。
"""

import threading
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional

from ..logs import get_logger

logger = get_logger("agent.interaction")

_ASK_USER_UNAVAILABLE = "（无法向用户提问：当前环境不支持交互）"
_ASK_USER_TIMEOUT = "（等待用户回答超时）"


class Interaction(ABC):
    """Agent 与外界交互的统一接口（4 个决策点）"""

    @abstractmethod
    def confirm_plan(self, plan) -> bool:
        """计划确认：返回是否继续执行该计划"""

    @abstractmethod
    def confirm_tool(self, name: str, args: Dict[str, Any]) -> bool:
        """工具审批：返回是否允许本次工具调用"""

    @abstractmethod
    def ask_user(self, question: str, options: List[str]) -> str:
        """向用户提问并返回回答文本"""

    @abstractmethod
    def confirm_review(self, verdict) -> bool:
        """终审确认：返回是否接受本次交付"""


class CallbackInteraction(Interaction):
    """把旧式 AgentCallbacks 包装成 Interaction（TUI / CLI / headless 零改动复用）"""

    def __init__(self, callbacks):
        self.callbacks = callbacks

    def confirm_plan(self, plan) -> bool:
        cb = getattr(self.callbacks, "on_plan_confirm", None)
        if cb is None:
            return True
        return bool(cb(plan))

    def confirm_tool(self, name: str, args: Dict[str, Any]) -> bool:
        cb = getattr(self.callbacks, "on_tool_call", None)
        if cb is None:
            # 安全默认：没有确认回调时拒绝需要确认的工具
            return False
        return bool(cb(name, args))

    def ask_user(self, question: str, options: List[str]) -> str:
        cb = getattr(self.callbacks, "on_ask_user", None)
        if cb is None:
            return _ASK_USER_UNAVAILABLE
        resp = cb(question, options)
        return "" if resp is None else str(resp)

    def confirm_review(self, verdict) -> bool:
        cb = getattr(self.callbacks, "on_review_confirm", None)
        if cb is None:
            return True
        return bool(cb(verdict))


class AutoInteraction(Interaction):
    """全自动交互（脚本/测试/无人工场景）：默认全部批准

    注意：工具审批全自动仍受命令黑名单约束；正式产品建议用 QueuedInteraction 或自定义实现。
    """

    def __init__(self, ask_reply: str = "（自动模式：请基于合理假设继续）"):
        self.ask_reply = ask_reply

    def confirm_plan(self, plan) -> bool:
        return True

    def confirm_tool(self, name: str, args: Dict[str, Any]) -> bool:
        return True

    def ask_user(self, question: str, options: List[str]) -> str:
        return self.ask_reply

    def confirm_review(self, verdict) -> bool:
        return True


class _Pending:
    __slots__ = ("event", "response")

    def __init__(self):
        self.event = threading.Event()
        self.response: Any = None


class QueuedInteraction(Interaction):
    """面向 Web（SSE/WebSocket + HTTP POST）的排队交互适配器

    用法（后续网页后端）：
        qi = QueuedInteraction(on_request=push_sse_event, timeout=300)
        loop = AgentLoop(client, callbacks, interaction=qi)
        # 前端收到 {"id": "req_1", "kind": "confirm_tool", "payload": {...}}
        # 用户点击后：POST /api/runs/{id}/answer {"request_id": "req_1", "answer": true}
        # 服务端调用 qi.submit("req_1", True)

    离线可单测：on_request 回调直接调用 submit（或另起线程）即可完成往返；
    超时返回安全默认（确认类 False，提问类超时提示）。
    """

    def __init__(
        self,
        on_request: Callable[[Dict[str, Any]], None],
        timeout: float = 300.0,
    ):
        self._on_request = on_request
        self.timeout = float(timeout)
        self._lock = threading.Lock()
        self._pending: Dict[str, _Pending] = {}
        self._seq = 0

    def _next_id(self) -> str:
        with self._lock:
            self._seq += 1
            return f"req_{self._seq}"

    def _request(self, kind: str, payload: Dict[str, Any], default: Any) -> Any:
        request_id = self._next_id()
        pending = _Pending()
        with self._lock:
            self._pending[request_id] = pending
        request = {"id": request_id, "kind": kind, "payload": payload}
        try:
            self._on_request(request)
        except Exception as e:
            logger.warning("交互请求发送失败（%s）: %s", kind, e)
            with self._lock:
                self._pending.pop(request_id, None)
            return default
        if not pending.event.wait(self.timeout):
            with self._lock:
                self._pending.pop(request_id, None)
            logger.info("交互请求超时（%s, id=%s）", kind, request_id)
            return default
        return pending.response

    def submit(self, request_id: str, answer: Any) -> bool:
        """外部回传用户答案；返回是否命中等待中的请求"""
        with self._lock:
            pending = self._pending.pop(str(request_id), None)
        if pending is None:
            return False
        pending.response = answer
        pending.event.set()
        return True

    def pending_count(self) -> int:
        with self._lock:
            return len(self._pending)

    def confirm_plan(self, plan) -> bool:
        payload = {
            "goal": getattr(plan, "goal", ""),
            "review_criteria": getattr(plan, "review_criteria", ""),
            "steps": [
                {
                    "id": getattr(s, "id", 0),
                    "title": getattr(s, "title", ""),
                    "action": getattr(s, "action", ""),
                    "acceptance": getattr(s, "acceptance", ""),
                }
                for s in (getattr(plan, "steps", None) or [])
            ],
        }
        return bool(self._request("confirm_plan", payload, False))

    def confirm_tool(self, name: str, args: Dict[str, Any]) -> bool:
        payload = {"name": name, "args": args or {}}
        return bool(self._request("confirm_tool", payload, False))

    def ask_user(self, question: str, options: List[str]) -> str:
        payload = {"question": question, "options": list(options or [])}
        resp = self._request("ask_user", payload, _ASK_USER_TIMEOUT)
        return "" if resp is None else str(resp)

    def confirm_review(self, verdict) -> bool:
        payload = {
            "deliverable": bool(getattr(verdict, "deliverable", False)),
            "summary": getattr(verdict, "summary", ""),
            "issues": list(getattr(verdict, "issues", None) or []),
            "new_steps": [
                {
                    "id": getattr(s, "id", 0),
                    "title": getattr(s, "title", ""),
                }
                for s in (getattr(verdict, "new_steps", None) or [])
            ],
        }
        return bool(self._request("confirm_review", payload, False))
