# 核心循环：把上下文、工具、预算、轨迹装进 run_agent

所有零件都准备好了：配置、决策契约、上下文、工具注册表、内置工具、记忆、知识库、轨迹、预算、断点恢复、重试熔断。这一课把它们装进发动机——`minilank/agent/loop.py` 的 `run_agent`。

## 这一步做什么

- 补全 `run_agent(task, llm, registry, *, history=None, max_steps=5, max_history_chars=None, memory_block="", trace=None, budget=None)`；
- 让循环会调用工具、会把观察回填、会在正确的地方停下来；
- 让 trace 事件和预算检查真正跑起来。

## 在框架里的位置

```
                    ┌──────────────── run_agent（本步）────────────────┐
task + history ──►  │ 1. build_system_prompt(tool_names, memory_block) │
                    │ 2. build_messages(...) → messages                │
                    │ 3. while True:                                   │
                    │      budget.check(...)  → 超限？→ budget 中止     │
                    │      steps >= max_steps → 步数中止                │
                    │      raw = llm.complete(messages, tools=schema)  │
                    │      decision = normalize_decision(raw)          │
                    │      final？ → done                              │
                    │      tool？  → registry.execute → 观察回填 messages │
                    │      每一步 → trace.emit(...)                    │
                    └──────────────────────────────────────────────────┘
       依赖：context ③、types ②、prompts（骨架）、registry ④、budget ⑨、trace ⑧
       被依赖：cli.build_agent ⑬
```

这是整个项目里唯一同时认识「模型、工具、上下文、预算、轨迹」的地方，也是面试时最值得逐行讲清楚的函数。

## 循环的完整契约

### 输入

| 参数 | 含义 |
|---|---|
| `task` | 本次任务字符串 |
| `llm` | 任何实现 `complete(messages, tools=None) -> dict` 的对象（`MockLLM` 或真实适配器） |
| `registry` | `ToolRegistry` 实例：提供 `schema()` 与 `execute(name, args)` |
| `history` | 可选旧对话消息列表（不会被修改） |
| `max_steps` | 最多调用模型多少次（`0` 直接停） |
| `max_history_chars` | 传给 `build_messages` 的历史字符预算 |
| `memory_block` | 拼进系统提示词的记忆片段 |
| `trace` | `TraceRecorder` 或 `None` |
| `budget` | `RunBudget` 或 `None` |

### 每一轮的顺序（非常关键）

1. **预算检查**（`budget` 非 `None` 时）：`reason = budget.check(tokens_used, tool_calls)`，非空 → 以 `status="budget"`、`reason=reason`、`answer=""` 结束；
2. **步数检查**：`steps >= max(0, int(max_steps))` → 以 `status="max_steps"`、`reason="max_steps"`、`answer=""` 结束；
3. **调用模型**：`raw = llm.complete(messages, tools=schema)`，`tokens_used += _usage_tokens(raw)`；
4. **规范化**：`decision = normalize_decision(raw)`，`steps += 1`；
5. 若 `final` → 以 `status="done"`、`answer=decision["answer"]`、`reason=""` 结束；
6. 若 `tool` → `emit("tool_call", step=steps, name=name, args=args)` → `observation = registry.execute(name, args)` → `tool_calls += 1` → `emit("tool_result", ...)` → 把两条消息追加进 `messages`，回到第 1 步。

为什么预算检查放在最前面？因为上一次工具调用可能刚把 token 或工具次数用满，下一轮就不应该再发起模型请求。为什么先 `normalize_decision` 再 `steps += 1`？`steps` 统计的是**成功拿到模型决策的次数**；规范化失败会抛异常，不算一步。

### 返回值

```python
{"status": "done" | "max_steps" | "budget",
 "answer": str, "steps": int, "tool_calls": int, "reason": str}
```

- `done`：`reason == ""`；
- `max_steps` / `budget`：`answer == ""`、`reason` 为 `"max_steps"` 或预算原因（`"max_tokens"` / `"max_seconds"` / `"max_tool_calls"`）。

### 消息与提示词

- `schema = registry.schema()`；`system_prompt = build_system_prompt([t["name"] for t in schema], memory_block)`；
- `messages = build_messages(system_prompt, history or [], task, max_history_chars)`；
- 工具往返追加进**同一个** `messages`：
  - `{"role": "assistant", "content": "tool_call: <name>(<args>)"}`（内容格式不限，但必须是 assistant 消息）；
  - `{"role": "tool", "name": name, "content": observation}`；
- 未知工具、被拒绝、工具异常都由 `registry.execute` 变成观察字符串（`error:...`），循环把它们当普通观察回填、继续下一轮，**不中断**。

### trace 事件

| 时机 | 事件 |
|---|---|
| 开始 | `run_start(task=task)` |
| 每次工具调用前 | `tool_call(step=steps, name=name, args=args)` |
| 工具执行后 | `tool_result(step=steps, name=name, observation=observation)` |
| 成功结束 | `step_end(step=steps, status="done")` → `run_end(success=True, usage={"total_tokens": tokens_used})` |
| 中止（预算/步数） | `run_aborted(reason=reason)` → `run_end(success=False, usage={"total_tokens": tokens_used})` |

这样第 8 步的 `summarize_events` 就能直接算：`tool_calls` = `tool_call` 事件数、`steps_done` = 1（成功时）、`success`、`aborted_reason`、`total_tokens`。`_usage_tokens(raw)` 已在 starter 里给出，直接复用。

## 实现骨架

```python
def emit(event_type, **data):
    if trace is not None:
        trace.emit(event_type, **data)

def finish(status, answer, reason):
    if status == "done":
        emit("step_end", step=steps, status="done")
        emit("run_end", success=True, usage={"total_tokens": tokens_used})
    else:
        emit("run_aborted", reason=reason)
        emit("run_end", success=False, usage={"total_tokens": tokens_used})
    return {"status": status, "answer": answer, "steps": steps,
            "tool_calls": tool_calls, "reason": reason}

emit("run_start", task=task)
while True:
    if budget is not None:
        reason = budget.check(tokens_used, tool_calls)
        if reason:
            return finish("budget", "", reason)
    if steps >= max(0, int(max_steps)):
        return finish("max_steps", "", "max_steps")
    raw = llm.complete(messages, tools=schema)
    tokens_used += _usage_tokens(raw)
    decision = normalize_decision(raw)
    steps += 1
    if decision["kind"] == "final":
        return finish("done", decision["answer"], "")
    # tool 分支 ...
```

## 常见坑

- 把 `steps` 写成「循环次数」却在 `llm.complete` 之前就 `+= 1`：模型调用失败时步数也算了一步，隐藏测试会按调用次数检查；
- 预算检查放在模型调用之后：预算已经用完还会多打一次模型；
- 工具调用后忘记 `messages.append(...)`：下一轮模型根本看不到观察，循环变成「失忆地重复同一动作」直到 `max_steps`；
- 工具返回错误时 `continue` 掉了但没有 `tool_calls += 1`，导致预算统计偏小；
- 成功结束时忘了 `step_end` / 中止时发了 `step_end(status="done")`；
- 直接 `messages = build_messages(...)` 后又修改 `history` 列表里的元素。

## 面试会怎么问（八股要点）

- **ReAct 的循环步骤与优缺点？** Think（模型根据上下文决定行动/回答）→ Act（执行工具）→ Observe（把结果写回上下文）→ 再 Think；优点是灵活、能根据反馈调整；缺点是步数不可预测、成本高、可能循环。
- **如何防止死循环？** 最大步数、最大工具调用次数、token/时间预算、重复动作检测、无进展早停、终止型工具提前收尾。答的时候说清「在循环的哪个位置检查、超限后返回什么」。
- **ReAct 与 Plan-and-Execute 的区别？** ReAct 每步临场决定，适合探索型短任务；Plan-and-Execute 先出完整计划再逐步执行、必要时重规划，适合多步依赖和需要先确认的任务。lank 是折中：先 PLAN（带验收标准）→ ACT（每步内部是 ReAct 工具循环）→ REVIEW。
- **验收标准前置为什么重要？** 先明确「怎样算完成」才能让审核有依据、让模型不跑偏、让中止与续跑有判断标准。
- **Reflection 什么时候有效？** 有外部反馈（测试失败、工具报错、审核不通过）时有效；没有新信息的自我反思容易重复错误、徒增 token。
- **CoT / ToT / GoT？** 都是「怎么想」：链式推理、树状多分支搜索回溯、图状合并复用；ReAct 是「想和做如何交替」。
- **HITL 放在哪些位置？** 计划确认（PLAN 后）、危险工具执行前（ACT 中）、审核不通过时（REVIEW）、以及失败/预算中止后的接管与恢复。
- **Agent Harness 需要什么？** 循环控制、工具管理、上下文管理、预算与中止、状态持久化、审批、可观测与评测。

## 对照 lank 源码

- `lank/agent/loop.py`：PLAN → ACT → REVIEW 状态机、`max_plan_steps`、`max_review_rounds`、无进展早停；
- `lank/ai_client.py`：每步内部紧凑的工具循环（`_execute_tool_calls`）与终结型工具提前收尾；
- `lank/agent/toolset.py`：按阶段给模型裁剪工具 schema；
- `lank/agent/planner.py`、`lank/agent/reviewer.py`：计划与审核的提示词契约。

## 一句话记住

**每一轮：先问预算、再问步数，然后才请求模型；拿到 final 就停，拿到 tool 就执行并回填观察——循环所有出口都必须干净、可解释、有 trace。**
