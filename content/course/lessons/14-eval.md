# 离线评测：让项目可回归、可比较

> 第 14 步：实现 `minilank/eval.py`——用固定任务集 + 断言，重复运行并给出通过率。

## 这一步做什么

- `check_result(case, result)`：按 case 里的断言检查一次运行结果，返回失败原因列表；
- `evaluate_cases(cases, runner)`：依次执行用例，输出通过率与失败明细。

## 在框架里的位置

```text
cases（task + 断言）→ runner(task) → result（status / answer / tool_calls）
                         ↓
               check_result(case, result) → reasons
                         ↓
         evaluate_cases → {total, passed, failed, pass_rate, failures}
```

评测的意义：改了一行 prompt 或工具描述，跑一遍评测就知道有没有退化——比「凭感觉聊两句」靠谱。

## 规则速查

`check_result(case, result)` 支持的断言

| 断言 | 检查 | 缺省 |
|---|---|---|
| `expect_status` | `result["status"] == 期望值` | 期望值缺省 `"done"` |
| `answer_contains` | 列表里每个子串都在 `result["answer"]` 中 | 无 |
| `tool_calls_min` | `result["tool_calls"] >= 该值` | 无 |
| `tool_calls_max` | `result["tool_calls"] <= 该值` | 无 |

- 每条失败原因要包含**断言名**和期望/实际值；`result` 缺字段用 `.get` 容错（`tool_calls` 缺省 0）。

`evaluate_cases(cases, runner)` 返回报告

| 字段 | 含义 |
|---|---|
| `total` / `passed` / `failed` | 用例总数、通过数、失败数 |
| `pass_rate` | `round(passed / total, 4)`，空用例集为 `0.0` |
| `failures` | `[{"id", "task", "reasons"}]`，只放失败用例；`id` 缺省用序号（从 1 开始） |
| `runner` 抛异常 | 记该用例失败，原因 `"runner_error: <异常类名>: <消息>"`，**不中断其他用例** |

## 一步步写

### check_result

1. 先兜底：`case = case or {}`；`result = result if isinstance(result, dict) else {}`；`reasons = []`
2. 逐项检查，失败就 `reasons.append("断言名: 期望...，实际...")`：
   ```python
   expected_status = case.get("expect_status", "done")
   if result.get("status") != expected_status:
       reasons.append("expect_status: 期望 %r，实际 %r" % (expected_status, result.get("status")))
   answer = str(result.get("answer", "") or "")
   for needle in case.get("answer_contains") or []:
       if str(needle) not in answer:
           reasons.append("answer_contains: 回答缺少 %r" % (str(needle),))
   ```
3. `tool_calls_min` / `tool_calls_max` 比较前先拿到整数（容错转 `int`，失败按 0）
4. 返回 `reasons`

### evaluate_cases

```python
total = passed = 0
failures = []
for index, case in enumerate(cases or [], 1):
    case = case if isinstance(case, dict) else {}
    total += 1
    try:
        result = runner(case.get("task", ""))
    except Exception as exc:
        reasons = ["runner_error: %s: %s" % (type(exc).__name__, exc)]
    else:
        reasons = check_result(case, result)
    if reasons:
        failures.append({"id": case.get("id", index), "task": case.get("task", ""), "reasons": reasons})
    else:
        passed += 1
failed = total - passed
pass_rate = round(passed / total, 4) if total else 0.0
return {"total": total, "passed": passed, "failed": failed, "pass_rate": pass_rate, "failures": failures}
```

## 易错点

- `expect_status` 有默认值 `"done"`：没写断言时，status 不是 `done` 也要算失败。
- 用 `case["tool_calls_min"]` 直接取：没写这个断言会 `KeyError`。
- `runner` 异常时直接让程序崩掉：要 `try/except` 包住并继续跑后面的用例。
- 失败原因里没写断言名：测试会检查 `expect_status` / `answer_contains` / `tool_calls_min` / `tool_calls_max` 这些词。

## 一句话记住

**固定任务集 + 可读断言 + 通过率报告，让每次改动都能被回归验证。**
