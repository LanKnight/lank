# 断点恢复：暂停不是清空，而是存档

预算把任务干净地停下来了，但停下来的任务不能白跑。这一课写 `minilank/agent/checkpoint.py`，让任务能从存档处接着跑。

## 这一步做什么

- 理解 checkpoint / resume 的接续语义；
- 补全 `prepare_resume(state)`：校验存档是否可恢复，过滤已完成步骤，把执行中的步骤重置为待执行；
- 保证不修改传入的存档对象。

## 在框架里的位置

`checkpoint.py` 负责「恢复前的纯计算」：读入上次保存的状态字典，决定接下来该跑哪些步骤。真正的读写文件在装配层/持久化层，不在本模块：

```
任务暂停 / 超预算中止
        │  保存 state = {"status": "paused",
        │                 "plan": {"steps": [...], "review_rounds_used": 1}}
        ▼
prepare_resume(state)                    ← 本步（minilank/agent/checkpoint.py）
        │  校验 + 过滤 done + in_progress → pending
        ▼
{"steps": [{"id": 2, "title": "读回确认", "status": "pending"}, ...],
 "review_rounds_used": 1}
        │
        ▼
只执行剩下的步骤，跳过已完成的
```

和 lank 的对应关系：lank 把计划写进 checkpoint（`~/.lank/runs/<id>.state.json`），`lank resume <run_id>` 读取后调用恢复逻辑，只跑 `status != "done"` 的步骤，并把中断时处于 `in_progress` 的步骤重置，避免「做了一半不知道做没做」。

## 核心知识：存档里有什么

一个可恢复的状态至少包含两部分：

1. **任务状态**：`status` 取 `running / paused / done / abandoned ...`。只有「正在跑」或「已暂停」的任务可以被恢复；已完成的再跑会重复交付，已放弃的不应该被悄悄续上；
2. **计划**（`plan`）：`steps` 列表，每步有 `id / title / status`，以及已经用掉的审核轮次 `review_rounds_used` 等计数。

恢复语义的设计要点：

- **只跑没做完的**：`status == "done"` 的步骤直接过滤掉；
- **中断的那一步要重做**：状态为 `in_progress` 的步骤说明上次可能在执行中被掐断，结果不可信，重置为 `pending`，从头执行（配合幂等保证重做安全）；
- 其他状态（`pending` / `blocked` 等）原样保留；
- 全部步骤都已完成时返回空步骤列表，而不是报错；
- 不可恢复（状态不对、没有步骤、state 不是字典）一律 `ValueError`，让调用方明确知道「这份存档不能用」。

## 动手之前：接口与规则

```python
prepare_resume(state) -> {"steps": [...], "review_rounds_used": int}
```

- `state` 不是字典 → `ValueError`；
- `state["status"]` 必须是 `"running"` 或 `"paused"`，否则 `ValueError`；
- `state["plan"]["steps"]` 必须是非空列表，否则 `ValueError`；
- 只保留 `status != "done"` 的步骤，保持原顺序；非字典的步骤条目跳过；
- `"in_progress"` 重置为 `"pending"`（浅拷贝 `dict(step)`，不改原对象）；其他状态原样保留；
- `review_rounds_used` 取 `plan.get("review_rounds_used", 0) or 0` 转 `int`，缺省为 `0`；
- 不修改传入的 `state`。

## 实现思路

```python
def prepare_resume(state):
    if not isinstance(state, dict):
        raise ValueError("state 非法")
    if state.get("status") not in ("running", "paused"):
        raise ValueError("该状态不可恢复")
    plan = state.get("plan") or {}
    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError("没有可恢复的计划步骤")
    result_steps = []
    for step in steps:
        if not isinstance(step, dict) or step.get("status") == "done":
            continue
        copy = dict(step)
        if copy.get("status") == "in_progress":
            copy["status"] = "pending"
        result_steps.append(copy)
    return {
        "steps": result_steps,
        "review_rounds_used": int(plan.get("review_rounds_used", 0) or 0),
    }
```

## 常见坑

- 允许 `status == "done"` 或 `"abandoned"` 恢复：前者会重复交付，后者违背「放弃」的语义；
- 把 `in_progress` 原样返回：恢复后那一步既不是待执行也不会被调度，任务卡死；
- 直接 `step["status"] = "pending"` 修改了传入的 `state`；
- `plan` 缺失或 `steps` 为空列表时继续往下走，返回空步骤却不报错；
- `review_rounds_used` 为 `None` 时 `int(None)` 崩掉，要用 `or 0` 兜底。

## 面试会怎么问（八股要点）

- **长任务 Agent 如何做断点恢复？** 在关键节点（每步开始/结束、工具调用后、预算中止时）把任务状态与计划快照持久化；恢复时校验状态可恢复、读取计划、跳过已完成步骤、把 `in_progress` 重置为 `pending` 并依赖幂等安全重做；同时要保存已用预算/审核轮次等计数，避免续跑后重复消耗。
- **断点恢复最难的是什么？** 状态一致性：外部副作用（写文件、发请求）已经发生但步骤还没标记完成，所以要么让写操作幂等并带幂等键，要么记录更细的进度（哪一步、哪个工具、参数是什么）。
- **和 checkpoint 相关的 trace 事件有哪些？** `checkpoint_saved`、`run_aborted(reason=...)`、恢复时的 `resume` 起始事件等，便于事后看出一次任务被中断和续接过几次。

## 对照 lank 源码

- `lank/agent/checkpoint.py`：lank 的存档结构与恢复辅助；
- `lank/resume_cli.py`：`lank resume <run_id>` 如何读取 `.state.json`、校验并续跑；
- `lank/agent/loop.py`：哪些时刻写 checkpoint、恢复后从哪个阶段继续。

## 一句话记住

**中止不是清空，而是存档；恢复只跑没做完的，做到一半的那一步要重做——所以写操作必须幂等。**
