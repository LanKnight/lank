# 工具注册表：让模型的手脚安全落地

`llm.py` 让模型能「说」，`context.py` 让模型能「看」，这一课写 `minilank/tools/__init__.py`，让模型能「做」。

## 这一步做什么

- 补全 `validate_arguments(schema, arguments)`：按参数 schema 检查模型传来的参数；
- 补全 `ToolRegistry`：注册工具、生成给模型看的 schema、执行前审批、执行后把结果/异常统一转成观察字符串。

## 在框架里的位置

工具层是循环的另一只手：`run_agent` 拿到 `{"tool": name, "args": ...}` 后，**不会自己去调用函数**，而是交给注册表：

```
循环：decision = {"kind": "tool", "name": "write_file", "args": {...}}
        │
        ▼
ToolRegistry.execute(name, args)        ← 本步（minilank/tools/__init__.py）
    1. 未知工具？        → "error:unknown_tool: <name>"
    2. 参数校验失败？    → "error:invalid_arguments: ..."
    3. 需要审批且被拒？  → "error:denied: <name>"（函数不会被调用）
    4. 调用 func(**args)
         ├─ ToolError    → err.to_observation()
         ├─ 其他 Exception → "error:<异常类名>: <消息>"
         └─ 成功         → str(结果)
        │
        ▼
返回的字符串交给循环，作为 role=tool 的观察回填给模型
```

`minilank/tools/errors.py` 里的 `ToolError(code, message, hint, retryable)` 是骨架提供的，直接 `from .errors import ToolError`，它的 `to_observation()` 会格式化成 `error:<code>: <message>（提示：<hint>）`。

## 为什么要有注册表

- **统一出口**：模型能看到的 `schema()`、能调用的 `execute()` 必须来自同一份注册信息，否则模型会调用不存在的工具；
- **安全边界**：模型给什么参数都不可信，必须在执行前校验类型和多余字段；
- **受控副作用**：写文件这类操作需要人工确认，审批逻辑不能散落在每个工具函数里；
- **可观察**：`execute` 永远返回字符串而不是抛异常——错误也是观察，模型可以据此改参数或换方案。循环不需要为每个工具写 try/except。

## 动手之前：接口与规则

### `validate_arguments(schema, arguments)`

- `schema` 形如 `{"path": {"type": "string", "required": True}, "count": {"type": "integer"}}`；
- 支持类型：`string / integer / number / boolean / array / object`；
- `arguments` 不是 `dict`（包括 `None`）时按 `{}` 校验；
- 返回错误列表（合法返回 `[]`），每条错误必须包含字段名：
  1. 缺少必填参数（`required` 缺省为 `False`）；
  2. 已有参数类型不匹配（`number` 接受 `int` / `float`；**`bool` 不算 `integer` / `number`**）；
  3. 多传了 schema 未声明的字段；
- 未知的 `type` 不报错（跳过该字段的类型检查）。

### `ToolRegistry`

- `__init__(approval="auto", confirm=None)`：`approval` 只能是 `auto / confirm / deny`，否则 `ValueError`；
- `register(name, func, description="", schema=None, *, needs_approval=False, readonly=True)`：名字去空白后非空、不能重复，`func` 必须可调用，否则 `ValueError`；工具以 `func(**args)` 调用；
- `schema()`：按注册顺序返回 `[{"name", "description", "parameters"}]`，`parameters` 是 schema 的**副本**；
- `get(name)`：返回原始函数，没有返回 `None`；
- `execute(name, args)`：**永远不抛异常**。处理顺序：
  1. 未知工具 → `"error:unknown_tool: <name>"`；
  2. `args` 为 `None` 按 `{}`；不是 `dict` → `"error:invalid_arguments: 参数必须是字典"`；校验失败 → `"error:invalid_arguments: " + "; ".join(errors)`；
  3. 审批：`needs_approval=False` 的工具永远放行；`needs_approval=True` 时：`auto` 放行、`deny` 拒绝、`confirm` 调 `confirm(name, args)`，只有返回 `True` 才放行；`confirm` 为 `None` 或自己抛异常都按拒绝（**fail-closed**）；拒绝返回 `"error:denied: <name>"`，且不调用工具；
  4. 调用与转换：`ToolError` → `to_observation()`；其他异常 → `"error:<异常类名>: <异常消息>"`；成功 → `str(结果)`。

## 实现思路

1. `_TYPE_CHECKS` 写成「类型名 → lambda」映射表，`bool` 单独排除：

```python
_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}
```

2. `validate_arguments` 两段循环：先遍历 schema 检查缺失与类型，再遍历 args 找多余字段；
3. `ToolRegistry` 内部用 `dict` 保存工具（Python 3.7+ 的 dict 保持插入顺序，`schema()` 直接按顺序遍历）；
4. `execute` 把「审批」抽成 `_approved(tool, args)`，把「调用」包在 `try` 里分类异常。

## 常见坑

- `isinstance(True, int)` 是 `True`：`bool` 会被误判成合法整数，`integer` 和 `number` 都要排除；
- `schema()` 直接返回内部 dict：调用方改一下 `parameters` 就污染了注册表，要返回副本；
- `args` 是 `None` 时 `arguments.get(...)` 崩溃，或 `args` 是列表时当成字典继续；
- `confirm` 回调自己抛异常导致 `execute` 违背「永不抛异常」的承诺；
- 参数校验失败却仍然执行工具（顺序反了），或者先审批再校验导致用户被无意义地弹窗。

## 面试会怎么问（八股要点）

- **工具容错要考虑哪些点？** 参数校验（缺必填、类型、多余字段）、结构化错误（`code / message / hint` 让模型能自我修正）、未知工具与异常分类、审批与拒绝、超时与只在只读/幂等时自动重试、幂等结果缓存、输出截断。
- **工具元数据为什么要声明 timeout / retryable / readonly / idempotent？** 它们决定框架的自动行为：只读/幂等才可安全自动重试；非幂等写操作重试需要幂等键；超时决定是否中止；审计和审批也依赖这些标记。lank 在 `lank/tools/__init__.py` 的 `execute_tool_result` 里就是按这些元数据决定重试与缓存的。
- **为什么错误要用结构化 code/message/hint？** 机器可路由（按 code 决定重试、拒绝、换参数）、模型可读（hint 指导修正）、日志可聚合审计；纯异常字符串既难分类也容易泄露内部细节。
- **确认门为什么必须 fail-closed？** 只要确认链路里出现异常/缺失/超时，默认结果必须是「不执行」；否则一个 bug 就会变成任意写文件。

## 对照 lank 源码

- `lank/tools/__init__.py`：工具的注册、schema 生成、`execute_tool_result`、`ToolExecutionResult`、幂等缓存与重试标记，是 mini-lank 注册表的完整版；
- `lank/tools/errors.py`：`ToolError(code, hint, retryable)` 的结构与分类；
- `lank/ai_client.py`：审批（`confirm_tool`）与 `approval` trace 事件在哪里触发。

## 一句话记住

**注册表把「模型请求」变成「受控执行」：先校验、再审批、再调用，任何失败都变成一条结构化观察回给模型，永远不把异常甩给循环。**
