"""
tools/errors.py - 工具层结构化错误与异常

- ToolErrorInfo：结构化错误信息（code / message / hint / retryable）
- ToolError：工具实现可主动抛出，携带结构化错误字段
- ToolTimeoutError：execute_tool 对带 timeout 元数据的工具执行超时时抛出
- WorkspaceSandboxError：工作区沙箱拒绝（独立异常，execute_tool 统一转成 sandbox_denied）
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ToolErrorInfo:
    """结构化工具错误（供模型/CLI/trace 消费）"""
    code: str
    message: str
    hint: str = ""
    retryable: bool = False

    def format(self) -> str:
        text = f"错误[{self.code}]: {self.message}"
        if self.hint:
            text += f"\n提示: {self.hint}"
        return text


class ToolError(Exception):
    """工具主动抛出的结构化错误（比返回普通字符串错误更利于路由/重试判断）"""

    def __init__(self, message: str, code: str = "execution_error",
                 hint: str = "", retryable: bool = False):
        super().__init__(message)
        self.info = ToolErrorInfo(
            code=str(code or "execution_error"),
            message=str(message),
            hint=str(hint or ""),
            retryable=bool(retryable),
        )


class ToolTimeoutError(Exception):
    """工具执行超过其 timeout 元数据限制"""

    def __init__(self, timeout: float, name: str = ""):
        self.timeout = float(timeout)
        self.name = str(name or "")
        super().__init__(f"工具 {self.name or '?'} 执行超时（{self.timeout:g}s）")


class WorkspaceSandboxError(Exception):
    """文件路径越出工作区，被工作区沙箱拒绝"""

    def __init__(self, path, workspace, reason: str = "outside_workspace"):
        self.path = str(path)
        self.workspace = str(workspace)
        self.reason = reason
        super().__init__(
            f"路径越界，已拒绝访问: {self.path}\n"
            f"  工作区: {self.workspace}\n"
            "  如需访问工作区外目录，请把目录加入配置 workspace_allow_outside，"
            "或设置 workspace_sandbox=false 关闭沙箱（不推荐）。"
        )
