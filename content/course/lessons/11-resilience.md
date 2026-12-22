# 调用稳定性：重试与三态熔断

> 第 11 步：实现 `minilank/resilience.py`——三态熔断器 + 带熔断的同步重试。

## 这一步做什么

- `CircuitBreaker`：`closed → open → half_open → closed/open` 三态熔断器（可注入时钟）；
- `call_with_retry`：对可重试异常自动重试，并配合熔断器快速失败。

## 三态熔断器

```text
closed（正常）
  └─ 连续失败达到 failure_threshold → open（记录打开时刻）
open（熔断，拒绝调用）
  └─ 冷却 cooldown_seconds 到期 → half_open（放行一次探针）
half_open（半开）
  ├─ record_success → closed（清零失败计数）
  └─ record_failure → open（重新计时）
```

## 规则速查

`CircuitBreaker(failure_threshold=3, cooldown_seconds=30.0, clock=time.monotonic)`

| 方法 / 参数 | 要求 |
|---|---|
| 构造校验 | `failure_threshold` 是 `>= 1` 的整数、`cooldown_seconds > 0`（都不能是 `bool`），否则 `ValueError` |
| `state()` | 返回当前状态；`open` 且冷却到期时**懒切换**为 `"half_open"` |
| `allow()` | `closed` → `True`；`open` 未到期 → `False`；`open` 刚到期 → 切 `half_open` 并放行**这一次**探针 → `True`；`half_open` 再调 → `False` |
| `record_success()` | 回 `closed`，`_failures = 0` |
| `record_failure()` | `_failures += 1`；`half_open` 或达到阈值 → `open` 并记录 `_opened_at = clock()` |

`call_with_retry(func, max_attempts=3, retry_on=(TimeoutError, ConnectionError), breaker=None)`

| 规则 | 要求 |
|---|---|
| `max_attempts` | 必须是 `>= 1` 的整数（`bool` 不合法），否则 `ValueError` |
| 熔断检查 | 调用前先 `breaker.allow()`，不允许 → `RuntimeError("circuit_open")`，**不调用 `func`** |
| 重试 | 只对 `retry_on` 里的异常重试，每次 `breaker.record_failure()`；用完次数抛**最后一次**异常 |
| 其他异常 | 直接抛出，不记熔断失败、不重试 |
| 成功 | `breaker.record_success()` 并返回结果 |

## 一步步写

### CircuitBreaker

1. `__init__` 校验两个参数，保存 `self.failure_threshold`、`self.cooldown_seconds`、`self._clock`，初始化 `self._state = "closed"`、`self._failures = 0`、`self._opened_at = 0.0`
2. `state()`：
   ```python
   if self._state == "open" and self._clock() - self._opened_at >= self.cooldown_seconds:
       self._state = "half_open"
   return self._state
   ```
3. `allow()`（关键：区分「刚到期」和「已经半开」）：
   ```python
   before = self._state
   current = self.state()
   if current == "closed":
       return True
   if before == "open" and current == "half_open":
       return True          # 这一次是探针
   return False             # half_open 状态下再调，不放行
   ```
4. `record_success` / `record_failure`：
   ```python
   def record_success(self):
       self._state = "closed"
       self._failures = 0

   def record_failure(self):
       self._failures += 1
       if self._state == "half_open" or self._failures >= self.failure_threshold:
           self._state = "open"
           self._opened_at = self._clock()
   ```

### call_with_retry

```python
if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or max_attempts < 1:
    raise ValueError("max_attempts 必须是 >= 1 的整数")
if breaker is not None and not breaker.allow():
    raise RuntimeError("circuit_open")
for attempt in range(max_attempts):
    try:
        result = func()
    except retry_on:
        if breaker is not None:
            breaker.record_failure()
        if attempt == max_attempts - 1:
            raise
    else:
        if breaker is not None:
            breaker.record_success()
        return result
```

## 易错点

- `allow()` 不记切换前的状态：`half_open` 下会一直返回 `True`，探针被放行多次（测试会查）。
- `state()` 不懒切换：`clk.now = 10.0` 后直接调 `state()` 也要看到 `"half_open"`。
- `record_failure()` 在 `half_open` 下忘了重新记录 `_opened_at`（重新计时）。
- 把 `ValueError` 也纳入重试：只有 `retry_on` 里的异常才重试，其他异常立即抛出。
- 冷却到期判断用 `>`：`clk.now == 10.0` 时已到期，要用 `>=`。

## 一句话记住

**错误分类决定重试；连续失败就熔断，冷却后只放一个探针，成功才恢复。**
