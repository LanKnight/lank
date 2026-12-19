# 预算护栏：给长任务装上刹车

轨迹让过程可见，但可见不等于可控。这一课写 `minilank/agent/budget.py`，给一次运行装上 token、时间、工具调用次数的三条刹车线。

## 这一步做什么

- 理解长任务为什么必须有预算护栏；
- 补全 `RunBudget(max_tokens=0, max_seconds=0, max_tool_calls=0, clock=time.monotonic)`；
- 实现 `check(tokens_used=0, tool_calls=0)`：按优先级返回中止原因。

## 在框架里的位置

`RunBudget` 由装配层创建、传给核心循环；循环**每一轮开始前**问一次预算，只有 `check` 返回 `""` 才继续调用模型：

```
budget = RunBudget(max_tokens=50_000, max_seconds=120, max_tool_calls=12)
run_agent(..., budget=budget)
   循环：
     reason = budget.check(tokens_used, tool_calls)
     if reason:  → status="budget", reason=reason, 发 run_aborted + run_end
     否则继续：调用模型 → 累计 tokens → 执行工具 → tool_calls += 1
```

注意计数由循环维护并传进来，`RunBudget` 本身只做「上限校验 + 当前是否超限」的纯判断；时间由注入的 `clock` 计算。这种无状态设计让它非常容易测试（注入假时钟）也容易在别处复用。

## 核心知识：预算的三条线与边界语义

| 维度 | 上限字段 | 触发条件 | 典型场景 |
|---|---|---|---|
| token | `max_tokens` | `tokens_used >= max_tokens` | 防止一次运行烧掉大量 token / 费用 |
| 时间 | `max_seconds` | `clock() - started >= max_seconds` | 防止外部工具或循环拖太久 |
| 工具调用次数 | `max_tool_calls` | `tool_calls >= max_tool_calls` | 防止模型反复调工具、死循环 |

- 某个上限为 `0` 表示该维度**不限制**；
- 三个上限必须是**非负数值**（`int`/`float`，`bool` 不算），否则构造函数抛 `ValueError`；
- 检查顺序固定为 **token → 时间 → 工具次数**（同时超限时返回优先级最高的原因）；
- 达到上限即触发（`>=`），不是超过才触发：上限是「最多允许」而不是「允许再多一个」。

真实项目里的预算通常还有：单次工具调用超时、单次模型输出最大 token、日配额 / 月配额、按任务类型的成本上限。lank 的 `RunBudget` 支持 `run_max_tokens` 与 `run_timeout_seconds`，在 `loop.py` 的入口与每轮之间检查，超限时干净中止并发 `run_aborted` 事件。

## 动手之前：接口与规则

```python
class RunBudget:
    def __init__(self, max_tokens=0, max_seconds=0, max_tool_calls=0, clock=time.monotonic): ...
    def check(self, tokens_used=0, tool_calls=0) -> str: ...
```

- 构造时校验三个上限都是非负数值（`bool`、负数、字符串、`None` 等抛 `ValueError`）；
- 构造时记录起始时刻 `self._started = clock()`；
- `check` 返回 `""` / `"max_tokens"` / `"max_seconds"` / `"max_tool_calls"`。

## 实现思路

```python
def _check_limit(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError("%s 必须是非负数值" % name)
    return value


class RunBudget:
    def __init__(self, max_tokens=0, max_seconds=0, max_tool_calls=0, clock=time.monotonic):
        self.max_tokens = _check_limit(max_tokens, "max_tokens")
        self.max_seconds = _check_limit(max_seconds, "max_seconds")
        self.max_tool_calls = _check_limit(max_tool_calls, "max_tool_calls")
        self._clock = clock
        self._started = clock()

    def check(self, tokens_used=0, tool_calls=0):
        if self.max_tokens and tokens_used >= self.max_tokens:
            return "max_tokens"
        if self.max_seconds and (self._clock() - self._started) >= self.max_seconds:
            return "max_seconds"
        if self.max_tool_calls and tool_calls >= self.max_tool_calls:
            return "max_tool_calls"
        return ""
```

## 常见坑

- 用 `if max_tokens is not None` 判断是否开启：本练习用 `0` 表示不限制，`if self.max_tokens` 才是正确判断；
- `bool` 是 `int` 子类：`RunBudget(max_tokens=True)` 不拦的话会变成「上限 1」；
- 触发条件写成 `>`：`max_tool_calls=1` 时会允许执行第 2 次工具调用，和「最多允许 N 次」的语义不符；
- 时间检查用 `time.time()` 而不是注入的 `clock`：测试无法拨表，而且系统时钟回拨会出问题（应使用 `time.monotonic`）；
- 检查优先级写反：预算用例会同时触发多个上限验证返回原因。

## 核心知识：token 统计为什么容易出错

- **流式响应**：很多 API 的流式返回里 `usage` 只出现在最后一个 chunk（需要显式开启 `stream_options.include_usage`），中途断流就统计不到；要在流结束后用本地估算或补一次统计；
- **缓存 token**：Prompt Caching 命中后输入 token 分「缓存命中/未命中」两类价格，只统计总 token 会算错成本；lank 的 `extract_usage` 会分别记录缓存命中 token；
- **工具输出与系统提示**：多轮工具调用时输入 token 会重复计费，应按每次请求分别累计；
- **失败请求**：超时/限流失败通常不计 token，但重试成功的那次会计入，预算统计要跟着成功响应走。

## 核心知识：写操作为什么要幂等

任务被预算中止后可能会「续跑」；如果续跑时重新执行写文件、发邮件、下单这类操作，就会重复副作用。工程手段：为每个写操作传幂等键（idempotency key），服务端按 key 去重并缓存结果；本地工具则记录「已执行」标记或先检查目标状态；重试策略上只对只读/幂等操作自动重试，非幂等写操作默认不重试或必须人工确认。lank 的工具元数据 `idempotent` / `retryable` 与幂等缓存（LRU + TTL）就是为这件事服务的。

## 面试会怎么问（八股要点）

- **流式响应为什么容易统计不到 token？** usage 在最后一个 chunk 才给出、需要显式开启；断流/超时/取消时拿不到最终统计；缓存 token 需要单独字段。
- **长任务怎么保证不失控？** 预算护栏（token/时间/工具次数）、最大步数、无进展早停、工具调用超时、checkpoint 存档、幂等写操作、预算事件可观测。
- **预算超限之后做什么？** 干净中止当前循环（不再发起新调用），把 status/reason/已用计数写进结果与 trace，保存断点供恢复，并把原因返回给调用方，而不是抛异常或静默截断。

## 对照 lank 源码

- `lank/agent/budget.py`：`RunBudget` 的完整实现（`run_max_tokens` / `run_timeout_seconds` 的检查点）；
- `lank/ai_client.py`：`extract_usage` 如何统计输入/输出/缓存 token，以及单次调用超时与重试；
- `lank/resilience.py`：限流与配额（QuotaExceeded）等上层预算。

## 一句话记住

**预算是「最多允许」不是「再多一个」：每轮先 check 再动手，超限就干净中止并留下原因；0 表示不限制。**
