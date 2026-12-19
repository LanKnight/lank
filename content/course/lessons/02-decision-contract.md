# 定下模型决策契约：final 还是 tool

骨架和配置已经立起来了，现在补第二块地基：**模型和你的循环之间到底怎么说话**。

## 这一步做什么

- 理解模型边界（`llm.py`）返回的原始决策；
- 补全 `minilank/types.py` 里的 `normalize_decision(raw)`；
- 把「模型返回」变成循环内部唯一认可的两种形状，脏数据在入口就被拦下。

## 在框架里的位置

`llm.py` 是骨架提供的模型边界（离线用 `MockLLM`），它返回的 `raw` 是一个普通字典；`types.py` 是**模型与循环之间最窄的关口**：

```
llm.complete(messages, tools)
        │  raw = {"final": "..."} 或 {"tool": "calculator", "args": {...}}
        ▼
normalize_decision(raw)          ← 本步（minilank/types.py）
        │
        ├─ {"kind": "final", "answer": "..."}      → 循环结束，返回最终回答
        └─ {"kind": "tool", "name": "...", "args": {...}} → 交给 registry.execute
```

后续 `agent/loop.py`（第 12 步）只会消费 `normalize_decision` 的输出：它不再关心模型原始返回里有没有多余字段、`args` 是不是 `None`、`final` 是不是数字。

## 为什么要多这一层「契约」

真实的模型 API（OpenAI / DeepSeek 等）返回的 tool_calls 是嵌套结构，还可能出现：

- 同时给出文本内容和 tool_calls；
- `arguments` 是 JSON 字符串、解析失败或不是对象；
- `tool` 名为空、带空白、不是字符串；
- 某些本地模型直接返回 `{"final": ...}` 这种简化格式。

如果不在入口统一规范，这些分支会散落到循环、轨迹、评测的每一处。mini-lank 的做法是：**循环只认 `{"kind": "final"}` 和 `{"kind": "tool"}` 两种决策，其他一切都在 `normalize_decision` 里整理或拒绝**。

## 动手之前：接口与规则

```python
normalize_decision(raw) -> dict
```

| 输入情况 | 输出 / 行为 |
|---|---|
| `raw` 不是 `dict`（`None`、字符串、列表） | 抛 `ValueError` |
| 含 `"final"` 键（即使值是 `""` / `None`） | `{"kind": "final", "answer": str}`，`None` 当 `""` |
| 同时含 `"final"` 和 `"tool"` | **final 优先** |
| 含 `"tool"` 键 | `{"kind": "tool", "name": 去空白后的名字, "args": dict}` |
| `tool` 名不是非空字符串 | 抛 `ValueError` |
| `args` 缺省或为 `None` | 当 `{}` |
| `args` 不是 `dict` | 抛 `ValueError` |
| 两个键都没有 | 抛 `ValueError` |

另外：返回的是**新字典**，`args` 也要复制一份（`dict(args)`），不能和 `raw["args"]` 共享引用——隐藏测试会改返回值验证原对象不受影响。

## 实现思路

```python
def normalize_decision(raw):
    if not isinstance(raw, dict):
        raise ValueError(...)
    if "final" in raw:
        value = raw["final"]
        return {"kind": "final", "answer": "" if value is None else str(value)}
    if "tool" in raw:
        name = raw["tool"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError(...)
        args = raw.get("args")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ValueError(...)
        return {"kind": "tool", "name": name.strip(), "args": dict(args)}
    raise ValueError(...)
```

注意 `usage` 等其他字段不进入决策字典：模型返回里的 `usage.total_tokens` 由循环在调用 `normalize_decision` 之前用 `_usage_tokens(raw)` 读取并累计。

## 常见坑

- 用 `raw.get("final")` 的真值判断：`{"final": ""}` 是合法的最终回答，必须用 `"final" in raw`；
- 忘记 `name.strip()`：`" calculator "` 会被规范化成 `"calculator"`，否则注册表里查不到；
- 直接返回 `raw["args"]`：后续谁修改了决策的 args，模型原始返回也被改了；
- `args` 是列表或字符串时没有拦住，到后面 `func(**args)` 才炸，错误离现场太远。

## 面试会怎么问（八股要点）

- **一次完整的 Function Calling 流程**：应用把 `tools`（名称、描述、参数 schema）随消息发给模型 → 模型判断需要工具时返回 tool call（名称 + 参数）→ 代码解析并做 schema 校验 → 按策略审批 → 执行工具 → 把结果作为观察回填到消息里 → 再次请求模型，直到模型给出最终回答。模型负责「决策」，代码负责「执行与兜底」。
- **怎么把工具描述和 schema 写好？** 名称动词化、描述说清「什么时候用 / 什么时候别用」、参数少而明确、必填项少、枚举值列全、给出示例；不要把整个工具清单塞成一个万能工具。

## 对照 lank 源码

- `lank/agent/types.py`：lank 里的消息、工具调用、结果等类型定义；
- `lank/ai_client.py`：看模型返回是如何被提取成工具调用并进入 `_execute_tool_calls` 的；真实 API 的解析分支比 mini-lank 多得多，但「入口收口」的思路一致；
- `lank/agent/prompts.py`：提示词里明确告诉模型「调用工具」与「最终回答」的输出约定。

## 一句话记住

**模型与循环之间只留两种决策：final 或 tool；所有原始返回都先在入口规范化，脏数据进不了主循环。**
