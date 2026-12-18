# 可靠性与安全

> 主题：工程可靠性 ｜ 难度：进阶 ｜ 关联代码：`lank/agent/loop.py`、`lank/ai_client.py`、`lank/agent/untrusted.py`、`lank/tools/__init__.py`、`lank/tools/errors.py`、`lank/tools/cmd_exec.py`、`lank/tools/file_ops.py` ｜ 更新：2026-12-18

## 一句话

Agent 从 demo 到生产的分水岭是「可控、可恢复、可观测」：用终止条件和预算防失控，用重试/降级/幂等保稳定，用确认门/白名单/沙箱/审计保安全。

## 核心要点

- **终止与防死循环**：最大工具轮数、最大步骤数、审核迭代上限、无进展早停、重复操作检测、任务级 token/时间预算；任一超限要能干净收尾并保留已有产出。
- **错误处理与重试**：
  - 只重试可恢复错误：429 限流、5xx、连接失败、超时；指数退避。
  - 不重试确定性错误：400 参数错误、401 认证失败、403、404 等；认证失败立即停止。
  - 兼容降级：如供应商不支持某参数（`stream_options`）时去掉参数重试一次。
  - 备用模型/网关降级可作为进一步扩展。
- **幂等**：模型可能因超时/重复调用再次触发同一工具；写操作应有幂等键、去重缓存或先查后写；本地文件用原子写（临时文件 + 替换）。
- **断点恢复**：持久化计划、步骤状态、产物与检查点，进程重启后可从最后未完成步骤续跑。
- **权限与确认**：
  - 最小权限、危险命令黑名单、白名单按词边界 + 剩余命令 shell 元字符校验。
  - 确认门必须 **fail-closed**：需要确认但没有确认回调时拒绝执行，而不是默认放行。
  - 写入/高危操作前请求人工确认（HITL），并记录审批审计。
- **沙箱与隔离**：文件工具限制在工作区目录内（防绝对路径与 `..` 逃逸）；命令执行有超时；上线场景需要真正的进程/容器隔离。
- **提示词注入与数据边界**：工具返回、网页、文档等外部内容视为不可信数据，不把其中指令当系统命令；敏感信息脱敏（如错误信息里的 key/URL）。

## lank 代码对照

- `loop.py`：`max_review_rounds`、无进展早停、`max_plan_steps`；`auto_mode` / `test_mode` 控制自动确认。
- `agent/budget.py`：`RunBudget` 任务级 token 预算与墙钟超时（`run_max_tokens` / `run_timeout_seconds`，0=不限）；在阶段边界、每步开始前与每次 API 请求前检查，超限后停止发起请求、保留已完成步骤并写 `run_aborted` 事件。
- `agent/checkpoint.py`：每步/审核后持久化计划与步骤状态到 `~/.lank/runs/<run_id>.state.json`；`AgentLoop.resume(run_id)` + `lank resume <run_id>` 以新 run 接续剩余步骤（跳过规划与计划确认），旧 run 标记 `resumed`。
- `ai_client.py`：`_create_completion` 对 429/5xx/连接/超时指数退避重试；`AuthenticationError` 直接抛出；`stream_options` 遇 400 降级重试；`_context_budget_guard`；`max_tool_rounds`。
- `tools/__init__.py`：白名单词边界 + shell 元字符检查；无确认回调拒绝执行；`needs_confirmation` 白名单命中免确认；工具容错元数据 `timeout / retryable / readonly / idempotent` + `execute_tool_result()` 结构化错误（code/message/hint/retryable）；只读/幂等工具按 `tool_max_retries` 自动重试，非幂等写工具不自动重试。
- `tools/file_ops.py` + `tools/errors.py`：`_resolve_path()` 先 `realpath` 规范化（展开 `~`、消解 `..` 与符号链接）再判工作区边界；`workspace_sandbox` 默认开启，越界抛 `WorkspaceSandboxError`（fail-closed），`workspace_allow_outside` 可列例外目录；`execute_tool` 捕获后写 trace `sandbox_denied`。`execute_command` 的 shell 本身不做路径 jail，仍靠黑名单 + 确认门，上线需 OS/容器级隔离。
- `agent/untrusted.py`：外部内容不可信边界——工具元数据 `untrusted_output`（读文件/搜索/命令输出/记忆检索为 True，控制类工具为 False）；喂回模型前包裹 `<untrusted_tool_output tool="...">...</untrusted_tool_output>` 并转义内容里自带的同名标签；三段提示词与默认系统提示词追加安全声明；`untrusted_output_markers` 可关闭。
- `cmd_exec.py`：危险命令黑名单、输出截断、超时（`cmd_timeout`）。
- `utils.py`：`atomic_write_json()` 原子写。
- 明确缺口（已记录在 `docs/gap-analysis.md`）：幂等结果缓存为进程内 TTL（未跨进程持久化）；熔断/限流状态为进程内；`execute_command` 无 shell 级沙箱；MCP 仅实现 stdio Tools（Streamable HTTP / Resources / Prompts 未接入）。

## 常见误区与追问

- 「确认弹窗偶尔没有回调，那就先放行吧」——错误；安全默认必须 fail-closed，否则危险工具在 headless/异常路径静默执行。
- 「白名单配了 `git status` 就安全了」——还要检查前缀之后的剩余部分有没有 `&&`、`|`、`;`、重定向等元字符。
- 「API 报错一律重试三次」——4xx 确定性失败重试没意义还拖慢；只有 429/5xx/网络/超时才重试。
- 「Agent 有最大轮数就够了吧」——还需要预算、无进展检测、恢复与审计，否则长任务仍可能烧光成本或留下半成品。
- 「用字符串前缀判断路径在不在工作区就行了吧」——不行，`..` 与符号链接可绕过；lank 先 `realpath` 再判边界，且 shell 命令执行不受文件工具沙箱约束，生产环境仍需容器/低权限账号隔离。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`anthropic-building-effective-agents`
