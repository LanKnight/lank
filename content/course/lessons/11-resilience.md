# 调用稳定性：重试与三态熔断

真实模型调用会超时、限流、偶发 5xx。这一课写 `minilank/resilience.py`，给调用层装上「重试」和「熔断」两个减震器。

## 这一步做什么

- 区分哪些错误该重试、哪些不该重试；
- 补全 `CircuitBreaker`：closed / open / half_open 三态熔断器（支持注入时钟）；
- 补全 `call_with_retry(func, max_attempts=3, retry_on=(TimeoutError, ConnectionError), breaker=None)`：按异常类型重试，与熔断器配合做快速失败。

## 在框架里的位置

`resilience.py` 包在「调用模型」这个动作的外面。mini-lank 的离线 `MockLLM` 不会失败，所以它不直接出现在 demo 主链路里；当你把 `llm` 换成真实模型适配器时，在适配器的 `complete()` 里这样用：

```
def complete(self, messages, tools=None):
    return call_with_retry(lambda: self._raw_call(messages, tools),
                           max_attempts=3, retry_on=(TimeoutError, ConnectionError),
                           breaker=self.breaker)
        │  成功 → 返回决策；失败 → 重试或抛异常；熔断打开 → 立即失败
        ▼
run_agent 的 llm.complete(...)
```

第 13 步的 `build_agent` 只依赖 `llm.complete(messages, tools)` 这个接口——把重试熔断写在适配器里，循环代码不用改一行。

## 核心知识：错误分类决定重试策略

| 错误类型 | 例子 | 策略 |
|---|---|---|
| 瞬时错误 | 超时、连接重置、429 限流、500/502/503/504 | 可以退避重试；429 要尊重 `Retry-After`；重试仍失败可考虑降级模型 |
| 客户端错误 | 400 参数错、401 未授权、403 无权限、404 模型不存在 | **不要重试、也不要降级**：换模型也一样错，应该直接暴露 |
| 业务错误 | 上下文超长、内容审核拒绝 | 不重试；改请求（截断/换模型）或直接失败 |
| 解析错误 | 模型返回非法 JSON | 可做一次格式修复重试或走结构化输出降级链（json_schema → json_object → 无） |

重试策略本身也有讲究：指数退避 + 随机抖动（避免重试风暴）、最大次数与总时长上限、只对幂等操作重试（非幂等写操作要么不重试，要么带幂等键）。本练习为了离线测试方便**不 sleep**，真实项目里在两次尝试之间加退避等待。

## 核心知识：三态熔断器

连续失败说明下游可能整体不可用，继续重试只会放大故障。熔断器像一个电路的保险丝：

```
             连续失败达到阈值                  冷却时间到
  closed ──────────────────────► open ─────────────────────► half_open
     ▲                             ▲                            │
     │        记录成功              │      探针失败                │
     └─────────────────────────────┼────────────────────────────┘
                                   │
                        记录成功 ───┘（half_open → closed）
```

- **closed**：正常放行；记录失败次数，连续失败达到 `failure_threshold` 进入 open；
- **open**：直接拒绝（`allow() == False`），不再浪费一次请求；记录打开时刻；
- **half_open**：冷却时间到后自动进入；只放行**一次**探针请求：
  - 探针成功 → 回到 closed，清零失败计数；
  - 探针失败 → 回到 open，重新计时。

本练习的状态规则：

- `state()` 返回 `"closed" | "open" | "half_open"`；open 且冷却到时会**懒切换**为 half_open；
- `allow()`：closed → `True`；open 冷却未到 → `False`；open 刚冷却到期时切到 half_open 并返回 `True`（放行这一次探针）；half_open 下再次调用返回 `False`；
- `record_success()`：状态置 closed、清零失败计数；
- `record_failure()`：计数 +1；half_open 下失败直接回 open 并重新计时；closed 下达到阈值回 open 并记时刻；
- 构造校验：`failure_threshold` 是 `>= 1` 的整数（`bool` 不算），`cooldown_seconds > 0`，否则 `ValueError`。

## 核心知识：限流与配额

- **熔断**：针对下游健康度，失败多了就停一会儿；
- **限流（RateLimiter）**：控制自己的请求速率（如每分钟 N 次），避免触发对方 429；
- **配额（Quota）**：按天/月累计 token 或费用，超出直接拒绝并给出原因（lank 的 `QuotaExceeded` 会发 `api_blocked` 事件）。
- 三者位置不同：熔断看「对方还行不行」，限流看「我发得太快没有」，配额看「今天钱花完没有」。

## 动手之前：接口与规则

```python
class CircuitBreaker:
    def __init__(self, failure_threshold=3, cooldown_seconds=30.0, clock=time.monotonic): ...
    def state(self) -> str: ...
    def allow(self) -> bool: ...
    def record_success(self) -> None: ...
    def record_failure(self) -> None: ...

call_with_retry(func, max_attempts=3, retry_on=(TimeoutError, ConnectionError), breaker=None)
```

`call_with_retry` 规则：

- `max_attempts` 必须是 `>= 1` 的整数，否则 `ValueError`；`func()` 不带参数；
- `breaker` 不为 `None` 时先问 `breaker.allow()`，返回 `False` 直接 `raise RuntimeError("circuit_open")`，**不调用 `func`**；
- 捕获 `retry_on` 中的异常：`breaker.record_failure()`；还没到 `max_attempts` 就继续，用完次数抛出**最后一次**异常；
- 其他异常直接抛出，**不计入**熔断失败；
- 成功：`breaker.record_success()` 并返回结果。

## 实现思路

```python
class CircuitBreaker:
    def __init__(self, failure_threshold=3, cooldown_seconds=30.0, clock=time.monotonic):
        # 校验参数 ...
        self._clock = clock
        self._state = "closed"
        self._failures = 0
        self._opened_at = 0.0

    def state(self):
        if self._state == "open" and self._clock() - self._opened_at >= self.cooldown_seconds:
            self._state = "half_open"
        return self._state

    def allow(self):
        before = self._state
        current = self.state()
        if current == "closed":
            return True
        if before == "open" and current == "half_open":   # 这次冷却刚到期：放行探针
            return True
        return False

    def record_success(self):
        self._state, self._failures = "closed", 0

    def record_failure(self):
        self._failures += 1
        if self._state == "half_open" or self._failures >= self.failure_threshold:
            self._state = "open"
            self._opened_at = self._clock()
```

`call_with_retry` 用 `for attempt in range(max_attempts)`，在 `except retry_on` 里记录失败并在最后一次 `raise`，`else` 分支记录成功并返回；`max_attempts=1` 时等价于不重试但依然检查熔断。

## 常见坑

- `allow()` 里先调 `self.state()` 做懒切换后，只按「现在的状态」判断，导致刚切到 half_open 的第一次 `allow()` 返回 `False`——探针永远放不出去。要先记住切换前的状态；
- half_open 下再次 `allow()` 返回 `True`，导致探针并发打爆下游；
- half_open 探针失败后忘记更新 `_opened_at`，熔断器立刻又半开；
- 把 `ValueError`（调用方 bug）也算作熔断失败；
- 重试时 `raise` 了第一次的异常而不是最后一次（保存 `last_error` 或直接在最后一次 `raise`）。

## 面试会怎么问（八股要点）

- **哪些错误该重试，哪些不该？** 超时/连接错误/429/5xx 可退避重试；400/401/403/404 和内容审核不重试不降级；结构化输出解析失败走格式降级链。重试要有次数与总时长上限，配合熔断与幂等。
- **熔断三态如何工作？** closed 正常统计失败 → 达阈值 open 直接拒绝 → 冷却后 half_open 放一个探针 → 成功回 closed / 失败回 open。
- **降级路由怎么做？** 主模型失败/熔断时切到备用模型，并在冷却窗口内保持粘性（不要每次请求都先打主模型）；401 这类鉴权错误对所有模型都一样，不降级。
- **Prompt Caching 与结构化输出？** 保持系统提示与工具定义前缀稳定以提高缓存命中，统计缓存命中 token 评估收益；结构化输出先试严格的 `json_schema`，不支持再降级 `json_object` / 纯文本解析，并对结果做校验与重试。

## 对照 lank 源码

- `lank/resilience.py`：`CircuitBreaker`、`RateLimiter`、`QuotaExceeded` 的完整实现与三态规则；
- `lank/ai_client.py`：重试与降级（`fallback_models` 粘性切换）、结构化输出的降级链、缓存 token 统计；
- `lank/utils.py`：带退避的重试辅助。

## 一句话记住

**只重试瞬时错误；失败多了用三态熔断快速失败，冷却后放一个探针探路——探针成功才恢复，失败就继续熔断。**
