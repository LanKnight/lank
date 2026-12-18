# 工具调用与工具设计

> 主题：工具调用 ｜ 难度：入门~进阶 ｜ 关联代码：`lank/tools/__init__.py`、`lank/tools/errors.py`、`lank/agent/untrusted.py`、`lank/agent/toolset.py`、`lank/ai_client.py`、`lank/tools/cmd_exec.py` ｜ 更新：2026-12-18

## 一句话

Function Calling 是模型输出「要调用哪个工具、参数是什么」的结构化请求，由你的代码校验并真正执行，再把结果回填给模型；工具设计的目标是让模型**选得对、用得稳、花得少**。

## 核心要点

- **完整流程**：声明工具 schema → 模型返回 `tool_calls(name, arguments)` → 你的代码解析参数、做权限与校验、执行工具、截断结果 → 以 `role=tool`（带 `tool_call_id`）追加结果 → 再次请求模型，直到不再出现 `tool_calls` 或达到上限。
- **描述与 Schema**：写清「什么时候用/什么时候不要用」、参数类型、必填项、枚举范围；描述简洁准确；工具粒度合理，不要把每个 API 都包一个工具。
- **结果设计**：返回对模型有意义、简洁的文本/结构化结果；控制 token（截断、摘要、分页），错误信息也要干净可读（不要把堆栈直接丢给模型）。
- **工具很多时**：分组、按阶段裁剪、按需检索/动态加载；稳定工具顺序有利于上下文缓存。
- **容错**：参数校验、超时、按错误类型重试（退避）、幂等（写操作）、熔断降级；确认门与白名单。工具元数据可声明 `timeout / retryable / readonly / idempotent`；只有只读或幂等工具才适合自动重试（防重复副作用）；错误用结构化 `code / message / hint` 回填模型，而不是把堆栈原样丢过去。
- **权限与安全**：最小权限；危险命令黑名单；白名单按词边界匹配并检查剩余命令中的 shell 元字符（防 `git status && rm -rf /`）；需要确认但无回调时必须拒绝（fail-closed）。
- **协议化**：MCP 把工具/资源/提示词做成标准协议，Host 内的 Client 连接外部 Server；与 Function Calling、Skills、Workflow、Subagent 是不同层次的概念。

## lank 代码对照

- 注册表模式：`register_tool(name, description, func, parameters, category, danger_level, approval, terminal)`；`execute_tool()` 做参数校验 + 执行 + 截断。
- 按阶段裁剪：`PLAN_PHASE_TOOLS = (submit_plan, ask_user)`；`REVIEW_PHASE_TOOLS = (submit_review,)`；执行阶段排除计划/审核控制工具（共 20 个）。
- 终结型工具：`submit_plan`、`step_done`、`submit_review` 执行成功即结束工具循环，不再多请求一轮收尾文本。
- 结果裁剪：`tool_output_limit` / `cmd_output_limit` + `utils.smart_truncate()`（首尾保留）。
- 安全：`needs_confirmation()` + `_is_allowlisted()`（词边界 + shell 元字符检查）；`cmd_exec` 危险命令黑名单与超时；无确认回调时拒绝执行；`file_ops` 工作区沙箱（越界写 `sandbox_denied`）；外部工具结果包裹不可信标记后再喂回模型。
- MCP 客户端：`mcp_client.py` 通过 stdio JSON-RPC 2.0 连接外部 Server，`tools/list` 分页发现工具并注册为 `mcp__<server>__<tool>`（`approval="confirm"`、`untrusted_output=True`、仅 ACT 阶段可用）；`lank mcp list|tools` 可查看。MCP 工具 `annotations`（`readOnlyHint / idempotentHint / destructiveHint`）会映射到工具的 `readonly / idempotent / retryable / danger_level`。
- 容错元数据与结构化错误：`register_tool(..., timeout=None, retryable=False, readonly=False, idempotent=None)`；只读工具默认幂等；`execute_tool_result()` 返回 `ToolExecutionResult{ok, output, error: ToolErrorInfo(code, message, hint, retryable), attempts, duration_ms, cached}`，`execute_tool()` 继续兼容 `(bool, str)`。错误码：`unknown_tool / invalid_arguments / sandbox_denied / timeout / execution_error`，MCP 另有 `mcp_error / mcp_tool_error`；工具可抛 `ToolError(message, code, hint, retryable)` 做业务级分类。带 `timeout` 的工具用守护线程等待上限判超时（无法强杀线程，外部调用仍需协议级超时）；`retryable=True` 且（`readonly` 或 `idempotent`）时按 `tool_max_retries`（默认 1）自动重试并写 trace `tool_retry`，写类非幂等工具强制不自动重试；`tool_result` 事件带 `error_code / attempts / cached`。
- 幂等结果缓存：`idempotent=True` 且非只读工具成功后按 `hash(工具名+工作目录+规范化参数)` 缓存结果（`tool_idempotency_ttl` 默认 300s、`tool_idempotency_cache_max` 256、可关），重复调用返回缓存并写 trace `tool_idempotent_hit`；只读工具不缓存；缓存仅进程内。

## 常见误区与追问

- 误区：「调用了工具就等于模型执行了」——执行永远在你的代码侧，模型只生成调用请求。
- 追问：工具结果为什么建议「首尾保留式」截断？——开头保留结构与上下文，结尾常是结论/错误摘要。
- 追问：lank 还缺什么？——跨进程幂等键存储（数据库唯一约束）、按工具级配额与全局分布式限流、shell 级沙箱隔离、MCP 的 Streamable HTTP/Resources/Prompts 扩展。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`anthropic-building-effective-agents`
