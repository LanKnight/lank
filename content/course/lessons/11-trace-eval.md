## 为什么学这一关

Agent 是「多轮模型调用 + 工具 + 状态机」的黑盒。只看最终回复，你根本不知道第几步跑偏了、钱花在哪、为什么这个任务失败了。**可观测与评测，是把 Demo 变成工程的分水岭。**

## 核心知识

### 1. trace 不是 logging

| | 日志 logging | trace |
|---|---|---|
| 面向 | 人读的文本 | 程序回放 / 统计 / 渲染 |
| 结构 | 自由字符串 | `run_id / ts / phase / type / data` |
| 粒度 | 零散 | 按一次 run 聚合的完整事件流 |

lank 的一次 run 会记录：`run_start`、阶段起止（耗时/token）、`plan_created / plan_confirmed`、`step_start / step_end`、`tool_call / tool_result / tool_denied`、`approval`、`review`、`memory_retrieve / memory_inject`、`llm_request`、`run_aborted`、`run_end`。`lank runs show <id>` 可以整条回放。

### 2. 任务级评测（eval harness）

模块单测保证代码不回归，但回答不了一个问题：**改完提示词/换了模型，任务成功率变好了吗？**

lank 的做法：

1. 固定任务集（`evals/*.json`），每个任务有独立工作区和可自动断言；
2. 断言类型：`file_exists`、`file_contains` / `file_not_contains`、`command`（退出码/stdout）；
3. 每次评测输出通过率、耗时、token、逐条断言，并与上次报告对比（通过率变化、成本增减、新增通过/失败任务）；
4. 记得在评测中关闭副作用（不写程序性记忆），并隔离工作目录。

### 3. 评测指标与 LLM-as-a-Judge

- 关注：任务完成率、工具调用正确率、延迟、token 成本、人工接管率；
- LLM-as-a-Judge 适合评开放式质量，但存在偏差：位置偏好、长度偏好、自我偏好；要打乱顺序、多个评委、给明确 rubric，并抽样人工校准；
- 固定任务 + 自动断言是「硬底线」，Judge 是「软质量」的补充。

### 4. Harness / Runtime

包在模型外面的基础设施：循环调度、工具注册与执行、上下文管理、流式输出、状态持久化、checkpoint 恢复、预算、沙箱、审批、可观测、评测。lank 的 `AgentLoop + 工具层 + 记忆 + trace + eval` 就是一个轻量 Harness。

## 本关代码实战

实现 `summarize_events(events)`：从事件列表统计 `tool_calls`、`steps_done`（`step_end` 且 `data.status == "done"`）、`success`（取 `run_end.data.success`，没有则 `None`）、`aborted_reason`（`run_aborted.data.reason`）、`total_tokens`（`run_end.data.usage.total_tokens`）。这正是 `lank runs list` 展示任务摘要的逻辑。

## lank 源码对照

- `lank/agent/trace.py`：事件落盘、`summarize_events()`、`format_event()`。
- `lank/eval_runner.py` + `lank/eval_cli.py`：评测集、断言、报告、对比、退出码。
- `lank/kb_eval.py`：RAG 检索侧评测（Hit/Recall/MRR/NDCG/拒答）。
- `lank/runs_cli.py`、`lank web` 的「任务轨迹 / 评测报告」页面：同一份数据的两种展示。

## 一句话记住

**trace 让过程可回放，eval 让改动可比较**；能拿数据证明变好了，才叫优化。
