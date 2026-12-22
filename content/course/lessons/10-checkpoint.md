# 断点恢复：暂停不是清空，而是存档

> 第 10 步：实现 `minilank/agent/checkpoint.py` 的 `prepare_resume(state)`——从存档里算出还要跑哪些步骤。

## 这一步做什么

- 校验存档是否可恢复；
- 过滤掉已完成的步骤，把中断时停在 `in_progress` 的步骤重置为 `pending`；
- 返回待执行步骤和已用审核轮次。

## 在框架里的位置

`state` 是之前任务落盘的存档（状态 + 计划步骤）。恢复时**不是从头再跑**，而是先算出剩余计划：

```text
state（paused / running）→ prepare_resume → {"steps": [未完成步骤...], "review_rounds_used": n}
                                        → 继续执行剩下的步骤
```

（在 lank 里对应 `lank resume`；mini-lank 只做恢复前的这一步计算，方便离线测试。）

## 规则速查

`state` 形如：

```python
{
  "status": "paused",              # running / paused / done / abandoned ...
  "plan": {
    "steps": [
      {"id": 1, "title": "创建文件", "status": "done"},
      {"id": 2, "title": "读回确认", "status": "in_progress"}
    ],
    "review_rounds_used": 1
  }
}
```

| 情况 | 要求 |
|---|---|
| 不可恢复 | `state` 不是 dict、`status` 不是 `"running"` / `"paused"`、`plan.steps` 不是非空列表 → `ValueError` |
| 步骤过滤 | `status == "done"` 的跳过；保持原顺序 |
| 状态重置 | `"in_progress"` → `"pending"`（浅拷贝，不改原对象）；其他状态原样保留 |
| 全部完成 | 返回 `steps: []`，不报错 |
| 返回 | `{"steps": [...], "review_rounds_used": int}`，轮次缺省 `0` |
| 输入 | 不修改传入的 `state` |

## 一步步写

1. **校验**：
   ```python
   if not isinstance(state, dict):
       raise ValueError("state 非法")
   if state.get("status") not in ("running", "paused"):
       raise ValueError("该状态不可恢复")
   plan = state.get("plan") or {}
   steps = plan.get("steps")
   if not isinstance(steps, list) or not steps:
       raise ValueError("没有可恢复的计划步骤")
   ```
2. **过滤与重置**：
   ```python
   result_steps = []
   for step in steps:
       if not isinstance(step, dict) or step.get("status") == "done":
           continue
       copy = dict(step)
       if copy.get("status") == "in_progress":
           copy["status"] = "pending"
       result_steps.append(copy)
   ```
3. **取审核轮次**：`int(plan.get("review_rounds_used", 0) or 0)`
4. **返回**：`{"steps": result_steps, "review_rounds_used": ...}`

## 小例子

```python
prepare_resume({
    "status": "paused",
    "plan": {"steps": [{"id": 1, "status": "done"},
                       {"id": 2, "status": "in_progress"},
                       {"id": 3, "status": "pending"}],
             "review_rounds_used": 2},
})
# {"steps": [{"id": 2, "status": "pending"}, {"id": 3, "status": "pending"}], "review_rounds_used": 2}
```

## 易错点

- 直接改 `step["status"] = "pending"`：原 `state` 被改了，测试会检查。
- 忘了校验 `state` 不是 dict / 是 `None` / 是字符串：要先挡掉这些。
- `plan.steps` 为空列表时返回空成功：空计划是**不可恢复**，要报错。
- `review_rounds_used` 缺失时直接 `plan["review_rounds_used"]`：会 `KeyError`。

## 一句话记住

**恢复 = 校验存档 + 去掉已完成 + 把进行中的重跑。**
