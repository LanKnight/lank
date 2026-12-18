# API 工程与模型接入

> 主题：模型接入工程 ｜ 难度：进阶 ｜ 关联代码：`lank/ai_client.py`、`lank/resilience.py`、`lank/utils.py`、`lank/model_config.py`、`lank/agent/toolset.py`、`lank/agent/trace.py` ｜ 更新：2026-12-18

## 一句话

API 工程是把大模型**稳定、可控、便宜**地接进产品的工程层：结构化输出、Prompt Caching、超时重试与错误分类、模型降级路由、成本可观测、密钥与错误脱敏——让 Demo 能在真实流量下不崩、不烧钱、可定位。

## 核心要点

- **结构化输出**：
  - 方式：JSON mode（`response_format={"type":"json_object"}`）、JSON Schema（`json_schema` + `strict`）、强制工具调用（function calling）、纯提示词约束；
  - 流程：声明 schema → 解析（容忍 ```json 代码块围栏）→ 最小 Schema 校验（type/required/enum/items）→ 失败返回可读错误或让模型修复重试；
  - 兼容降级：供应商不支持 `json_schema` 返回 400 时，按 `json_schema → json_object → 仅提示词约束` 逐级降级并记录事件，别让整个任务失败。
- **Prompt Caching**：
  - 供应商缓存相同请求前缀的计算结果（命中后更便宜、延迟更低）；
  - 命中条件通常是前缀完全一致，所以系统提示词、工具 schema 及其**注册顺序**要稳定，把变化大的用户输入、检索内容放后面；
  - 统计缓存命中 token 与命中率：OpenAI `prompt_tokens_details.cached_tokens`，DeepSeek `prompt_cache_hit_tokens`。
- **超时 / 重试 / 错误分类**：
  - 只重试可恢复错误：429 限流、5xx、连接失败、超时；指数退避 + 次数上限；
  - 不重试确定性错误：400 参数/结构错误、401 认证失败、403、404；401 应立即失败；
  - 流式请求需要 `stream_options.include_usage` 才能拿到 usage；供应商不认该参数时去掉重试一次。
- **模型网关 / 降级路由**：
  - 主模型重试耗尽且错误可降级时，按配置的 `fallback_models` 顺序切换备用模型；`model_fallback` 事件审计；
  - 认证错误不降级（同一 Key 换模型仍失败）；模型不存在/上下文超限等 400 可尝试备用模型；
  - 成功后粘性使用备用模型，避免每个请求都先打主模型；按任务难度选模型、成本配额是进一步扩展。
- **熔断 / 限流 / 配额（韧性）**：
  - 熔断器三态：closed → open（连续失败达阈值，快速失败不发请求）→ half-open（冷却后只放行一个探测请求）→ 成功 closed / 失败 open；按模型维度统计，failed-open 时若配置了备用模型可降级；
  - 本地限流：滑动窗口计数（如每分钟请求上限），超限直接拒绝并提示 retry_after；分布式场景需网关/Redis 全局限流；
  - 每日 token 配额：读持久化当日用量，超限停止请求，防成本失控；配额与单任务预算配合。
- **幂等与结果缓存**：写操作按「工具名 + 工作区 + 规范化参数」生成幂等键/TTL 结果缓存，重复调用直接返回缓存而不重复产生副作用；只读工具不缓存防过期读；非幂等写入即使标记 retryable 也不自动重试；持久化幂等键可扩展到数据库唯一约束。
- **可观测与安全**：
  - 记录每次调用的模型、上下文构成（system/tools/messages 字符数）、耗时、token 与缓存命中、降级事件；
  - 错误翻译成可读提示；API Key 环境变量优先、日志与错误里脱敏（不泄露完整 Key/URL）；不把原始堆栈直接回填给模型。

## lank 代码对照

- `lank/ai_client.py`：
  - `extract_usage()`：同时解析对象/dict 的 `prompt_tokens / completion_tokens / total_tokens` 与缓存命中（`prompt_tokens_details.cached_tokens` 或 `prompt_cache_hit_tokens`）；
  - `_record_usage_dict()`：累计 `total_cached_tokens`，有缓存命中时以 `record_token_usage(..., cached_tokens=...)` 增量落盘；`usage_summary()` 输出缓存命中数与占输入比例；`reset_usage()` 归零；
  - `_create_completion()`：429/5xx/连接/超时指数退避重试；401 不重试；流式自动带 `stream_options={"include_usage": True}` 且 400 时降级去参重试；支持 `response_format`；主模型失败按 `fallback_models` 降级并写 trace `model_fallback`（粘性切换 `self.model`）；
  - `structured_complete(messages, schema, ...)`：`json_schema`（`structured_output_mode` 决定起点、`structured_output_strict` 控制 strict）→ 400 自动降级 `json_object` → `none`；`parse_json_content()` 去代码块围栏并解析；`validate_json_schema()` 校验 type/required/properties/items/enum；降级写 `structured_output_degraded`；失败返回 `(False, None, error)`；
  - 安全：`_safe_display_url()` / `_format_error()` 脱敏 Key 与 URL；`_format_error` 对熔断/限流/配额异常输出可读中文提示。
- `lank/utils.py`：`record_token_usage(prompt, completion, total, cached_tokens=0)` 写入 `stats.json` 的 `total_cached_tokens` 与按天 `cached_tokens`；`get_stats_summary()` 显示缓存命中比例；`get_today_tokens()` 供每日配额检查。
- `lank/agent/toolset.py`：按阶段裁剪工具 schema 并保持注册顺序稳定，减少固定前缀 token 并利于 Prompt Caching。
- `lank/resilience.py`：`CircuitBreaker`（三态、按模型 `_breaker_for`，`circuit_breaker_threshold=5` / `circuit_breaker_cooldown=60`）、`RateLimiter`（滑动窗口，`api_rate_limit_rpm=0` 默认关闭）、`QuotaExceeded`（`api_daily_token_quota`，`utils.get_today_tokens()` 读当日 stats）；拦截写 trace `api_blocked`（reason=circuit_open/rate_limit/quota）。
- 幂等缓存（工具层）：`tools/__init__.py` 对 `idempotent=True` 且非只读工具缓存成功结果（key 含工具名+工作目录+参数哈希，`tool_idempotency_enabled/ttl=300/cache_max=256`）；命中返回 `ToolExecutionResult.cached=True` 并写 trace `tool_idempotent_hit`，重复调用不再执行副作用；只读工具不缓存；仅进程内缓存。
- 明确边界：结构化输出解析/校验失败当前直接返回错误（未做自动修复重试）；未实现按 token 精确计费/费用核算；熔断/限流状态为 AIClient 实例进程内，不跨进程共享；幂等结果缓存不跨进程持久化（重启后失效），无按工具级配额。

## 常见误区与追问

- 「结构化输出就是提示词写『请返回 JSON』」——需要 schema 约束 + 解析 + 校验 + 降级路径，并容忍模型偶尔加 Markdown 代码块或漏字段。
- 「所有 API 错误都重试三次」——400/401/403 等确定性错误重试只是浪费时间和额度；只重试 429/5xx/连接/超时，认证失败立刻停。
- 「Prompt Caching 是自动的，不用管」——前缀一变就失效：工具顺序/系统提示词不稳定、把时间戳/随机 ID 放前面都会导致无法命中。
- 「备用模型随便切」——要区分错误类型（401 降级无意义）、记录降级事件、成功后粘性切换，并注意不同模型能力/参数差异。
- 追问：为什么流式请求的 token 统计常常是 0？——流式末 chunk 默认不带 usage，需要 `stream_options.include_usage`（不兼容供应商则降级重试），否则统计失真。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`anthropic-context-engineering`
