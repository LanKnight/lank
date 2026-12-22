# 轨迹记录：让每一步可回放、可汇总

> 第 8 步：实现 `minilank/agent/trace.py`——事件流记录器 + 摘要汇总。

## 这一步做什么

- `TraceRecorder`：`emit(type, **data)` 追加一条带时间戳的事件；
- `summarize_events(events)`：从事件流汇总工具调用数、完成步数、是否成功、中止原因、总 token。

## 为什么 trace ≠ logging

- `logging` 是给人看的文本，级别、格式自由，适合排查；
- `trace` 是**结构化事件流**：每条是 `{"type", "ts", "data"}`，机器可回放、可聚合、可评测。lank 里存成 `~/.lank/runs/<run_id>.jsonl`，`lank runs show` 回放；后面的评测与预算统计都基于它。

## 规则速查

`TraceRecorder(clock=time.time)`

| 成员 | 要求 |
|---|---|
| `__init__(clock=time.time)` | `self.events = []`，保存 `self._clock = clock`（测试可注入假时钟） |
| `emit(type, **data)` | 追加 `{"type": type, "ts": self._clock(), "data": data}` 并返回它 |
| `summary()` | `return summarize_events(self.events)` |

`summarize_events(events)` → 固定 5 个键：

| 键 | 取值 |
|---|---|
| `tool_calls` | `type == "tool_call"` 的事件数 |
| `steps_done` | `type == "step_end"` 且 `data.status == "done"` 的事件数 |
| `success` | **最后一个** `run_end` 的 `data.success`，没有为 `None` |
| `aborted_reason` | **最后一个** `run_aborted` 的 `data.reason`，没有为 `""` |
| `total_tokens` | 最后一个 `run_end` 的 `data.usage.total_tokens`（缺省 0），没有为 0 |

## 一步步写

1. **TraceRecorder**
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
2. **summarize_events**：先建默认摘要，再遍历事件按 `type` 分支更新：
   ```python
   summary = {"tool_calls": 0, "steps_done": 0, "success": None,
              "aborted_reason": "", "total_tokens": 0}
   for event in events or []:
       if not isinstance(event, dict):
           continue
       etype = event.get("type")
       data = event.get("data") or {}
       if etype == "tool_call":
           summary["tool_calls"] += 1
       elif etype == "step_end":
           if data.get("status") == "done":
               summary["steps_done"] += 1
       elif etype == "run_aborted":
           summary["aborted_reason"] = str(data.get("reason", "") or "")
       elif etype == "run_end":
           summary["success"] = data.get("success")
           usage = data.get("usage") or {}
           try:
               summary["total_tokens"] = int(usage.get("total_tokens", 0) or 0)
           except (TypeError, ValueError):
               summary["total_tokens"] = 0
   return summary
   ```
   这里**不需要 break**：后出现的 `run_end` / `run_aborted` 自然覆盖前面的。

## 小例子

```python
summarize_events([])
# {"tool_calls": 0, "steps_done": 0, "success": None, "aborted_reason": "", "total_tokens": 0}
```

## 易错点

- `emit` 忘了 `return event`。
- `data` 直接写 `event["data"]`：事件可能缺 `data`，用 `event.get("data") or {}`。
- 用 `data["usage"]["total_tokens"]` 取值：`usage` 缺失会 `KeyError`。
- 事件名写错：是 `tool_call`（下划线），不是 `tool-call`。

## 一句话记住

**每一步都留结构化事件，事后才能回放、汇总和定位问题。**
