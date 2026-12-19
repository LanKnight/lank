"""工具层统一错误：用错误码区分「参数问题 / 被拒绝 / 执行失败」（骨架提供）。"""


class ToolError(Exception):
    """工具执行失败；code 是给模型和日志看的稳定错误码。"""

    def __init__(self, code, message, hint="", retryable=False):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)
        self.hint = str(hint)
        self.retryable = bool(retryable)

    def to_observation(self):
        """转成回填给模型的观察字符串：error:<code>: <message>（有 hint 时附在末尾）。"""
        text = "error:%s: %s" % (self.code, self.message)
        if self.hint:
            text += "（提示：%s）" % self.hint
        return text
