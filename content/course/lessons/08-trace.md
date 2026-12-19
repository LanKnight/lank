# 轨迹记录：让每一步可回放、可汇总

到这里，项目已经能看、能做、能记、能查了。但它出了问题你怎么知道卡在哪一步？这一课写 `minilank/agent/trace.py`，给项目装上「黑匣子」。

## 这一步做什么

- 理解 trace 与普通 logging 的区别；
- 补全 `TraceRecorder(clock=time.time)`：`emit(type, **data)` 生成带时间戳的事件，`events` 保存全部事件，`summary()` 汇总；
- 补全 `summarize_events(events)`：从事件流里算出工具调用数、完成步数、成功与否、中止原因、token 用量。

## 在框架里的位置

`trace.py` 是核心循环的旁路记录器：循环每做一个关键动作就调用 `trace.emit(...)`；运行结束后用 `trace.summary()` 得到摘要。它不参与决策，但决定了你能不能排障、能不能做评测：

```
run_agent(..., trace=trace)
   ├─ emit("run_start", task=...)
   ├─ emit("tool_call", step=1, name=..., args=...)
   ├─ emit("tool_result", step=1, name=..., observation=...)
   ├─ emit("step_end", step=2, status="done")
   └─ emit("run_end", success=True, usage={"total_tokens": 9})
                │
                ▼
   trace.summary() → {"tool_calls": 1, "steps_done": 1, "success": True,
                      "aborted_reason": "", "total_tokens": 9}      ← 本步
```

第 12 步的循环会按上面的约定发事件，第 13 步装配时把 `TraceRecorder` 交给 `build_agent`。

## 核心知识：trace 和 logging 的区别

- **logging** 是零散文本，按时间和级别追加，适合「记录发生了什么」；
- **trace** 是围绕一次运行的结构化事件流：每个事件有 `type`、时间戳 `ts`、数据 `data`；有开始/结束边界，能回答「这次运行调了几次工具、在第几步停的、为什么停、花了多少 token」；
- trace 可以**回放**（按事件顺序还原过程）、可以**断言**（评测时检查是否调用了某个工具）、可以**汇总**（生成成本与成功率报表）。

lank 把每次运行的 trace 落到 `~/.lank/runs/<run_id>.jsonl`，每行一个 JSON 事件，`lank runs list/show` 就是读这些文件；`format_event` / `summarize_events` 负责把事件变成可读文本和统计。

## 动手之前：接口与规则

### `TraceRecorder`

- `__init__(clock=time.time)`：保存时钟与 `self.events = []`；时钟可注入假时钟，方便测试时间戳；
- `emit(type, **data)`：构造 `{"type": type, "ts": clock(), "data": data}`，追加到 `self.events` 并返回该事件；
- `summary()`：等价于 `summarize_events(self.events)`。

### `summarize_events(events)`

事件形如 `{"type": "tool_call", "data": {...}}`，返回：

| 字段 | 规则 | 缺省 |
|---|---|---|
| `tool_calls` | `type == "tool_call"` 的事件数量 | `0` |
| `steps_done` | `type == "step_end"` 且 `data.status == "done"` 的数量 | `0` |
| `success` | 最后一个 `type == "run_end"` 事件的 `data.success` | `None` |
| `aborted_reason` | 最后一个 `type == "run_aborted"` 的 `data.reason`（转字符串） | `""` |
| `total_tokens` | 最后一个 `run_end` 的 `data.usage.total_tokens`（int，缺失/非法按 0） | `0` |

要求：对缺失字段容错（用 `.get`，事件不是 dict、`data` 缺失或为 `None` 都不能崩），**不修改输入列表**。

## 实现思路

```python
class TraceRecorder:
    def __init__(self, clock=time.time):
        self._clock = clock
        self.events = []

    def emit(self, type, **data):
        event = {"type": type, "ts": self._clock(), "data": data}
        self.events.append(event)
        return event

    def summary(self):
        return summarize_events(self.events)
```

`summarize_events` 用一个循环按 `etype` 分支累计：`tool_call` 自增；`step_end` 判断 `data.get("status") == "done"`；`run_aborted` 覆盖 `aborted_reason`；`run_end` 覆盖 `success` 并用 `(data.get("usage") or {}).get("total_tokens", 0)` 取 token。因为是「最后一个生效」，记得不要 `break`。

## 常见坑

- `emit` 不返回事件：调用方有时需要拿到事件对象做断言；
- 用全局 `time.time()` 而不是注入的 `clock`：测试时间戳就不稳定；
- 对 `run_end` 的 `usage` 直接 `data["usage"]["total_tokens"]`：缺字段的事件会直接让汇总崩掉；
- 用 `sum` 之外的逻辑把多个 `run_end` 的 token 加起来：契约是「最后一个 `run_end`」，一轮运行只有一个结束事件；
- 修改了传入的 `events` 列表（比如 `pop` 或 `sort`）。

## 面试会怎么问（八股要点）

- **Agent 的 trace 应该记录什么？** 运行边界（run_start/run_end/run_aborted）、模型请求（消息数、工具数、token、耗时、是否命中缓存）、每次工具调用与结果、步骤状态、审批/中止/预算事件、最终结果。结构上按事件流记录，能回放、能聚合。
- **评估 Agent 为什么比评估单次 LLM 难？** 输出是多步轨迹而非单段文本，同一任务有多种正确路径；要同时看结果正确性、过程合理性（工具选择、步数）、成本与延迟，还要评估鲁棒性（扰动下是否稳定）。
- **什么是 LLM-as-a-Judge，有哪些偏差？** 用强模型按评分标准给回答打分；常见偏差：位置偏差、冗长偏好、自我偏好、打分漂移。缓解：成对比较 + 交换顺序、给明确 rubric 和示例、多次采样取平均、人工抽检校准。
- **什么是 Agent Harness / Runtime？** 包在模型外面的运行骨架：循环控制、工具执行、上下文管理、预算、审批、状态持久化、可观测与评测。mini-lank 的 `loop + tools + trace + budget + cli` 就是一个最小 Harness。
- **怎么设计离线评测与回归？** 固定任务集（含边界与拒答用例）+ 自动断言（状态、关键内容、工具调用次数、文件产物）+ 报告对比（与上次/基线比通过率、成本、步数），新改动先跑回归。

## 对照 lank 源码

- `lank/agent/trace.py`：`TraceRecorder`、`format_event`、`summarize_events` 与 `ContextVar` 上下文传递——mini-lank 的 `TraceRecorder` 是它的极简版；
- `lank/runs_cli.py`：`lank runs list/show` 如何读取和展示 `~/.lank/runs/` 的事件流；
- `lank/eval_runner.py`：评测 runner 如何消费 trace 摘要。

## 一句话记住

**trace 是可回放、可断言、可汇总的结构化事件流；没有 trace，Agent 出问题时你只能靠猜。**
