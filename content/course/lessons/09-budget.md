# 预算护栏：给长任务装上刹车

> 第 9 步：实现 `minilank/agent/budget.py` 的 `RunBudget`——token、时间、工具次数三重上限。

## 这一步做什么

- `__init__` 校验三个上限并记录起始时间；
- `check(tokens_used, tool_calls)` 按固定顺序检查，返回 `""` 或超限原因。

## 三条刹车线

| 维度 | 触发条件（开启时） | 返回 |
|---|---|---|
| token | `tokens_used >= max_tokens` | `"max_tokens"` |
| 时间 | `已用秒数 >= max_seconds` | `"max_seconds"` |
| 工具次数 | `tool_calls >= max_tool_calls` | `"max_tool_calls"` |

- 某个上限为 `0` 表示**不限制**该维度；
- 检查顺序固定：**token → 时间 → 工具次数**，先命中先返回；
- 边界是 `>=`：达到上限就触发。

## 规则速查

| 位置 | 要求 |
|---|---|
| 参数校验 | 三个上限必须是非负数值；`bool`、负数、字符串、`None` → `ValueError` |
| 起始时间 | `__init__` 里保存 `self._clock = clock`，`self._started = clock()` |
| 已用秒数 | `self._clock() - self._started`（时钟可注入，测试用假时钟） |
| 返回值 | `""` 表示还能继续，否则返回上面的原因字符串 |

## 一步步写

1. **校验小函数**（三个上限共用）：
   ```python
   def _check_limit(value, name):
       if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
           raise ValueError("%s 必须是非负数值" % name)
       return value
   ```
2. **`__init__`**：
   ```python
   self.max_tokens = _check_limit(max_tokens, "max_tokens")
   self.max_seconds = _check_limit(max_seconds, "max_seconds")
   self.max_tool_calls = _check_limit(max_tool_calls, "max_tool_calls")
   self._clock = clock
   self._started = clock()
   ```
3. **`check`**（顺序固定）：
   ```python
   if self.max_tokens and tokens_used >= self.max_tokens:
       return "max_tokens"
   if self.max_seconds and (self._clock() - self._started) >= self.max_seconds:
       return "max_seconds"
   if self.max_tool_calls and tool_calls >= self.max_tool_calls:
       return "max_tool_calls"
   return ""
   ```

## 小例子

```python
b = RunBudget(max_tokens=100)
b.check(tokens_used=99)    # ""
b.check(tokens_used=100)   # "max_tokens"
```

## 易错点

- `isinstance(value, bool)` 漏掉：Python 里 `bool` 是 `int` 子类，`True` 会被当成 1。
- 把 `0` 当上限：`max_tokens=0` 是「不限制」，条件里要先写 `if self.max_tokens`。
- 比较用 `>`：`tokens_used == max_tokens` 时就已经该中止了，要用 `>=`。
- `__init__` 里忘了记 `clock()` 起始时刻，或 check 时调用了两次 `clock()`。

## 一句话记住

**预算在每轮开头先查：0 表示不限，达到就返回原因，让循环干净地停。**
