"""LLM 边界：真实模型和离线测试都实现同一个 complete(messages, tools) 接口。

决策格式（循环会再用 types.normalize_decision 规范化）：
  {"final": "最终回答"}
  {"tool": "工具名", "args": {...}}
可选字段：{"usage": {"total_tokens": 120}}，循环用它累计预算消耗。
"""


class MockLLM:
    """按脚本依次返回决策的离线模型，方便测试与演示。

    responses 的每一项可以是：
      - dict：直接返回（会被复制一份，字典本身不会被改）；
      - callable(messages, tools) -> dict：根据当前消息动态决定。
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, messages, tools=None):
        self.calls.append({
            "messages": [dict(m) for m in messages],
            "tools": list(tools or []),
        })
        if not self.responses:
            raise RuntimeError("MockLLM 的脚本响应已经用完")
        item = self.responses.pop(0)
        if callable(item):
            return item(messages, tools)
        return dict(item)
