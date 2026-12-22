# 核心循环：把上下文、工具、预算、轨迹装进 run_agent

> 第 12 步：实现 `minilank/agent/loop.py` 的 `run_agent`——整个项目的发动机。

## 这一步做什么

- 把前面写好的模块串成一个完整循环：**Think → Act → Observe → 直到 final 或中止**；
- 每轮开头先查预算与步数，再调模型、规范化决策、调工具、回填观察。

## 在框架里的位置

`cli.run` → `run_agent(task, llm, registry, ...)`：它负责组织 `context`（消息）、`types`（决策）、`tools`（执行）、`budget`（刹车）、`trace`（事件）、`prompts`（系统提示）。

## 循环顺序（非常重要）

```python
while True:
    # 1) 每轮开头先查停止条件
    if budget is not None:
        reason = budget.check(tokens_used, tool_calls)
        if reason:
            return finish("budget", "", reason)        # status="budget"
    if steps >= max_steps:
        return finish("max_steps", "", "max_steps")
    # 2) 请求模型
    raw = llm.complete(messages, tools=schema)
    tokens_used += _usage_tokens(raw)
    # 3) 规范化决策
    decision = normalize_decision(raw)
    steps += 1
    if decision["kind"] == "final":
        return finish("done", decision["answer"], "")
    # 4) 调工具，把观察回填进 messages，继续下一轮
    ...
```

| 返回值字段 | 含义 |
|---|---|
| `status` | `"done"` / `"max_steps"` / `"budget"` |
| `answer` | 最终回答；中止时 `""` |
| `steps` | 成功调用的模型次数（`llm.complete` 次数） |
| `tool_calls` | 工具调用次数 |
| `reason` | 中止原因；`done` 时为 `""` |

## 消息、提示词与 trace

- 开头准备：
  ```python
  schema = registry.schema()
  system_prompt = build_system_prompt([t["name"] for t in schema], memory_block)
  messages = build_messages(system_prompt, history or [], task, max_history_chars)
  ```
- 工具往返追加进**同一个** `messages`：
  ```python
  messages.append({"role": "assistant", "content": "tool_call: %s(%s)" % (name, args)})
  messages.append({"role": "tool", "name": name, "content": observation})
  ```
- 工具被拒绝 / 未知工具不会中断循环：`registry.execute` 返回 `error:...` 字符串，照常回填。
- 不修改传入的 `history`（`build_messages` 已做浅拷贝）。
- `trace` 不为 `None` 时：
  - 开始：`run_start(task=task)`
  - 每次工具：调用前 `tool_call(step=steps, name=name, args=args)`，调用后 `tool_result(step=steps, name=name, observation=observation)`
  - 成功：`step_end(step=steps, status="done")` → `run_end(success=True, usage={"total_tokens": tokens_used})`
  - 中止：`run_aborted(reason=reason)` → `run_end(success=False, usage={"total_tokens": tokens_used})`

## 一步步写

1. 准备 `schema`、`system_prompt`、`messages`，以及计数器 `steps = tool_calls = tokens_used = 0`
2. 写内部小函数：
   - `emit(event_type, **data)`：`trace` 不为 `None` 时 `trace.emit(...)`
   - `finish(status, answer, reason)`：按上面规则发事件，然后返回 5 个字段的结果字典
3. `emit("run_start", task=task)`，进入 `while True`
4. 按「循环顺序」四步实现：预算 → 步数 → 模型 → 分支（final 返回；tool 执行并回填）
5. tool 分支：`emit tool_call` → `observation = registry.execute(name, args)` → `tool_calls += 1` → `emit tool_result` → append assistant/tool 两条消息

## 小例子

```python
res = run_agent("算 2+3", MockLLM([
    {"tool": "add", "args": {"a": 2, "b": 3}},
    {"final": "结果是 5"},
]), registry, max_steps=5)
# {"status": "done", "answer": "结果是 5", "steps": 2, "tool_calls": 1, "reason": ""}
```

## 易错点

- 把 `steps += 1` 放在调用模型之前：`max_steps=0` 时会多调一次模型。
- 只在循环外查一次预算：预算是每轮开头都要查（模型响应耗时长、token 累计都会在下轮被拦下）。
- 忘了把观察消息 role 写成 `"tool"` 并带 `name`：下一轮模型看不到工具结果。
- trace 中止路径不发 `run_aborted` 或发错 `run_end(success=False)`：`tr.summary()` 会不对。

## 一句话记住

**每轮顺序：先查刹车（预算/步数）→ 问模型 → 规范化决策 → 执行工具回填观察 → 直到 final。**
