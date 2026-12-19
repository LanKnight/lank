# 离线评测：让项目可回归、可比较

`python run.py --demo` 能跑通说明「主路径通了一次」。但改完代码怎么知道没有变坏？这一课写 `minilank/eval.py`，给项目补上固定任务集 + 断言 + 通过率报告的离线评测。

## 这一步做什么

- 补全 `check_result(case, result)`：按 case 中的断言检查一次运行结果，返回失败原因列表；
- 补全 `evaluate_cases(cases, runner)`：依次执行用例并汇总成评测报告，runner 异常不中断整批；
- 理解为什么评测要「固定任务集 + 自动断言 + 与基线对比」。

## 在框架里的位置

`eval.py` 位于项目最外层，它可以调用前面所有模块完成验收：

```
cases（固定任务集）+ runner（通常是 build_agent(...)["run"] 或带工作区的包装函数）
        │
        ▼
evaluate_cases(cases, runner)            ← 本步（minilank/eval.py）
        │  每个 case：result = runner(case["task"])
        │             reasons = check_result(case, result)
        ▼
{"total", "passed", "failed", "pass_rate", "failures": [{"id", "task", "reasons"}]}
        │
        ▼
与上一次报告对比通过率 / 工具调用数 / 失败用例，发现回归
```

示例用法：

```python
from minilank.cli import build_agent
from minilank.eval import evaluate_cases

def make_runner(ws):
    agent = build_agent(demo_llm(), overrides={"workspace": ws})
    return lambda task: agent["run"](task)

cases = [
    {"id": "demo", "task": DEMO_TASK, "answer_contains": ["14"], "tool_calls_min": 3},
    {"id": "budget", "task": "一直调工具", "expect_status": "budget", "tool_calls_max": 2},
]
report = evaluate_cases(cases, make_runner("eval_ws"))
```

## 核心知识：评测设计的三问

1. **固定任务集是什么？** 一组稳定的输入，覆盖主路径、边界（空输入、拒答、预算中止）、以及曾经出过 bug 的回归用例；
2. **断言什么？** 能做确定性断言的优先：状态码、关键答案片段、工具调用次数区间、文件产物是否存在与内容；开放性问题再用 LLM-as-Judge 打分；
3. **和谁比？** 和上一次报告 / 基线版本比，关注通过率、平均步数、工具调用数、token 成本与失败用例的变化，而不是只看一次绝对分数。

### 断言设计要点

- 断言「结果」也断言「过程」：例如不仅要求回答包含 14，还要求 `tool_calls >= 3`，防止模型硬编答案；
- 断言要**可解释**：失败原因里写清是哪条断言、期望值与实际值，否则报告没用；
- 用例要**幂等隔离**：每个用例用独立工作区或在运行前清理产物，避免用例之间互相影响；
- 评测要**能容错**：单个用例 runner 抛异常只记该用例失败，不能拖垮整批评测。

### LLM-as-a-Judge 的边界

开放式回答（是否流畅、是否有帮助、忠实度）难以写死断言，常用强模型按 rubric 打分。但它有已知偏差：位置偏差、偏爱长回答、偏爱自家模型、分数漂移。缓解手段：成对比较并交换顺序、给明确评分标准和示例、多次采样取均值、定期人工抽检校准。**能写确定性的断言时，不要用 Judge。** lank 的评测以断言为主（`lank eval` 读取 `evals/smoke.json`，检查 `file_exists` / `file_contains` / `command`），报告之间可对比；Judge 只作为补充。

## 动手之前：接口与规则

### `check_result(case, result) -> list[str]`

支持的断言：

| 断言 | 规则 | 缺省 |
|---|---|---|
| `expect_status` | `result["status"]` 必须相等 | `"done"` |
| `answer_contains` | 字符串列表，`result["answer"]` 必须包含每个子串 | 不检查 |
| `tool_calls_min` | `result["tool_calls"] >= 该值` | 不检查 |
| `tool_calls_max` | `result["tool_calls"] <= 该值` | 不检查 |

- 每条失败原因必须包含断言名（`expect_status` / `answer_contains` / `tool_calls_min` / `tool_calls_max`）以及期望/实际值；
- 对 `result` 缺字段容错（`result` 不是字典按 `{}`；`tool_calls` 缺失或非法按 `0`）；
- 全部满足返回 `[]`。

### `evaluate_cases(cases, runner) -> dict`

- 依次对每个 case 调用 `runner(case["task"])`；
- `runner` 抛异常：该用例记为失败，原因 `["runner_error: <异常类名>: <消息>"]`，**继续处理后面的用例**；
- 失败原因取 `check_result(case, result)`；通过的用例不计入 `failures`；
- `failures` 每条 `{"id": 用例 id, "task": 任务, "reasons": [...]}`；`id` 缺省用它在列表里的序号（从 1 开始）；
- 返回 `{"total", "passed", "failed", "pass_rate", "failures"}`，`pass_rate = round(passed / total, 4)`（空用例集 `total=0, passed=0, failed=0, pass_rate=0.0, failures=[]`）。

## 实现思路

```python
def check_result(case, result):
    case = case or {}
    result = result if isinstance(result, dict) else {}
    reasons = []
    expected = case.get("expect_status", "done")
    if result.get("status") != expected:
        reasons.append("expect_status: 期望 %r，实际 %r" % (expected, result.get("status")))
    answer = str(result.get("answer", "") or "")
    for needle in case.get("answer_contains") or []:
        if str(needle) not in answer:
            reasons.append("answer_contains: 回答缺少 %r" % (str(needle),))
    tool_calls = result.get("tool_calls", 0) or 0
    if case.get("tool_calls_min") is not None and tool_calls < int(case["tool_calls_min"]):
        reasons.append("tool_calls_min: 期望至少 %d，实际 %s" % (int(case["tool_calls_min"]), tool_calls))
    if case.get("tool_calls_max") is not None and tool_calls > int(case["tool_calls_max"]):
        reasons.append("tool_calls_max: 期望最多 %d，实际 %s" % (int(case["tool_calls_max"]), tool_calls))
    return reasons
```

`evaluate_cases` 用 `try/except Exception` 包住 `runner(task)`，异常时直接构造 `runner_error` 的 reasons；否则调用 `check_result`；最后算 `failed = total - passed` 与 `pass_rate`。

## 常见坑

- `tool_calls_min` 用 `if case.get("tool_calls_min")` 判断：值为 `0` 时会被当成「没设置」——要用 `is not None`；
- 用例清单为空时 `passed / total` 除零；
- `runner` 抛异常没有捕获，导致一条坏用例让整份报告都没有；
- 失败原因只写「失败」不写哪条断言、期望与实际，排查时等于没写；
- 用例之间共享同一个工作区却不清理：前一个用例写的文件影响了后一个用例。lank 的评测运行器为每个用例准备独立目录，并在报告里记录耗时与断言明细。

## 面试会怎么问（八股要点）

- **如何设计离线评测与回归流程？** 定义固定任务集与断言（结果 + 过程 + 产物）→ 每次改动跑全量 → 生成结构化报告 → 与上次/基线对比通过率、平均步数、成本 → 失败用例归因（是模型、工具、上下文还是代码问题）→ 把修过的 bug 补成回归用例。
- **LLM-as-a-Judge 的偏差与缓解？** 位置/长度/自我偏好/漂移；成对比较 + 交换顺序、rubric + 示例、多次采样、人工抽检；能用确定性断言就别用 Judge。
- **要关注哪些指标？** 任务通过率、步骤数、工具调用次数与错误率、token 成本、延迟、中止率与中止原因分布、拒答正确率（该拒答时是否拒答）。

## 对照 lank 源码

- `lank/eval_runner.py`：固定任务集、三种断言（文件存在 / 文件包含 / 命令）、独立工作区、历史报告对比；
- `lank/eval_cli.py` 与 `evals/smoke.json`：评测集格式与命令行入口；
- `lank/agent/trace.py`：评测过程中依赖的轨迹摘要。

## 一句话记住

**评测就是「固定任务集 + 可解释断言 + 与基线对比」；单条用例失败不拖垮整批，报告要能让人一眼看出哪条断言、期望什么、实际什么。**
