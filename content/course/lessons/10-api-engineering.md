## 为什么学这一关

模型调用不像普通的 HTTP 请求：会限流、会超时、会返回不合格式的文本、会让账单失控。API 接入层做不好，Agent 的能力再强也上不了线。

## 核心知识

### 1. 结构化输出：不要只靠「请返回 JSON」

常见方式从强到弱：

1. `response_format=json_schema`（严格 schema 约束）；
2. `json_object`（保证是 JSON，但不保证字段）；
3. 仅提示词约束（最弱，供应商不支持时兜底）。

lank 的 `structured_complete()` 按 `json_schema → json_object → 提示词约束` 自动降级，遇到 400 写 `structured_output_degraded` 事件；拿到文本后还要**去掉代码块围栏、解析、按 schema 校验**，失败如实返回错误。

### 2. Prompt Caching

供应商会缓存请求前缀（system 提示词、工具定义等）。**保持顺序稳定、把不变的内容放前面**，就能提高命中率、降低成本与延迟。收益要能看见：解析 OpenAI 的 `prompt_tokens_details.cached_tokens` 或 DeepSeek 的 `prompt_cache_hit_tokens`，落盘并显示命中比例。

### 3. 重试与降级路由

- **可重试**：429、5xx、连接错误、超时 → 指数退避；
- **不重试**：401 认证失败（换模型也没用）、400 参数错误；
- **可降级**：重试耗尽后按 `fallback_models` 顺序切换备用模型（模型不存在、上下文超限等 400 也可尝试备用模型），成功后粘性使用备用模型。

### 4. 熔断、限流与配额（三种不同的保护）

| 机制 | 防什么 | 怎么做 |
|------|--------|--------|
| 熔断器 | 下游持续故障时还不停打 | closed → open（冷却）→ half-open 放一个探测请求 |
| 限流 | 突发流量打爆 RPM | 滑动窗口计数，超限立即拒绝并给 `retry_after` |
| 日配额 | 一天把预算烧光 | 读当日累计 token，超限直接拦截 |

拦截要写 trace（`api_blocked`），方便排查与审计。

### 5. 流式调用的统计细节

流式默认不返回 usage——必须带 `stream_options={"include_usage": True}`；部分兼容供应商不认识该参数会返回 400，需要去参重试。缓存命中 token 的字段各家不同，解析要兼容。

## lank 源码对照

- `lank/ai_client.py`：`structured_complete()`、`_create_completion()` 的重试/降级、`extract_usage()` 缓存字段解析。
- `lank/resilience.py`：`CircuitBreaker` 三态、`RateLimiter` 滑动窗口、`QuotaExceeded`。
- `lank/utils.py`：`record_token_usage(..., cached_tokens=)` 与统计摘要。
- 配置：`fallback_models`、`circuit_breaker_threshold=5`、`circuit_breaker_cooldown=60`、`api_rate_limit_rpm`、`api_daily_token_quota`。

## 一句话记住

接入层要回答四个问题：**输出格式怎么保证、缓存怎么命中、失败怎么重试/降级、失控怎么拦截**。
