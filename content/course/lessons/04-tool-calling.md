## 为什么学这一关

模型不能直接改文件、跑命令——它只能「说」自己想调哪个工具。真正把事情做成、又不闯祸，靠的是你写的工具层：schema、校验、审批、执行、错误分类、重试边界。

## 核心知识

### 1. 一次完整的 Function Calling 往返

1. 请求里带上 `tools`（工具名、描述、参数 JSON Schema）。
2. 模型返回 `tool_calls`：每个调用带 `id`、函数名、JSON 参数字符串。
3. **你的代码**解析参数 → 校验 → 过确认门 → 执行工具。
4. 把结果作为 `role="tool"` 消息（带 `tool_call_id`）追加回消息列表。
5. 再请求模型，直到它不再调用工具、或命中终止条件。

顺序不能错：带 `tool_calls` 的 assistant 消息必须在 tool 结果之前，否则 API 直接报错。

### 2. 怎么写好工具描述与 schema

- 描述写清「做什么 + 什么时候用 + 边界」，参数用 `enum` 收敛可选值；
- 工具粒度适中：太粗模型不会用，太细选择困难；
- 必填参数与类型明确，避免模型「猜」；
- 参数校验不能省：模型会传错类型、漏字段、编造字段。

### 3. 容错元数据

每个工具应该声明自己的「脾气」：

- `timeout`：单次执行上限；
- `readonly`：只读，可安全重试；
- `idempotent`：重复执行结果一致（如覆盖写），才允许自动重试；
- `retryable`：错误是否属于可恢复类型。

**非幂等写工具绝不自动重试**——重复扣款、重复发送的代价远比失败大。重试只给「只读或幂等 + 可重试」的工具。

### 4. 确认门必须 fail-closed

需要确认的工具，在**没有确认回调**或回调异常时，默认结果必须是「拒绝」，绝不能静默执行。命令白名单也一样：必须校验前缀之后的剩余部分不能带 shell 元字符（`; | & > < $` 等），否则白名单就形同虚设。

### 5. 结构化错误

不要只抛一串异常文本。用 `code / message / hint / retryable` 的结构化错误（如 `invalid_arguments`、`sandbox_denied`、`timeout`、`mcp_tool_error`），模型能据此修正，日志和 trace 也能直接按错误码统计。

## 本关代码实战

实现 `validate_arguments(schema, args)`：检查必填参数、类型（`string/integer/number/boolean/array/object`）以及未声明的多余参数，返回错误信息列表（每条包含字段名）。这就是 lank 工具层执行前的第一道校验。

## lank 源码对照

- `lank/tools/__init__.py`：注册表、参数校验、确认策略（`approval`）、失败重试、幂等结果缓存。
- `lank/tools/errors.py`：`ToolErrorInfo` / `ToolError` / `ToolTimeoutError` 与结构化错误码。
- `lank/ai_client.py`：首轮回填、工具循环、`tool_call` 与 `tool_result` 事件（含耗时、错误码、重试次数）。
- `lank/tools/cmd_exec.py`：危险命令黑名单、输出截断与超时。

## 一句话记住

工具不是「让模型调函数」这么简单，而是**schema 约束 + 参数校验 + fail-closed 审批 + 有边界的重试 + 可审计的错误**。
