# 评测与可观测性

> 主题：评测与观测 ｜ 难度：进阶 ｜ 关联代码：`lank/agent/trace.py`、`lank/runs_cli.py`、`lank/eval_runner.py`、`lank/eval_cli.py`、`evals/smoke.json`、`lank/agent/types.py`、`tests/test_smoke.py` ｜ 更新：2026-12-18

## 一句话

能证明 Agent「变好了、没变坏、花得值」靠两件事：**可观测性**（trace 记录每次任务的过程与成本）和**评测**（用任务集与指标量化结果）；两者也是网页教学里展示 ReAct 轨迹与实验对比的数据基础。

## 核心要点

- **为什么 Agent 评估更难**：多步状态、非确定性、工具副作用、环境交互；只看最终文本远远不够。
- **指标体系**：
  - 结果指标：任务成功率 / 交付达标率。
  - 过程指标：工具选择与参数准确率、步骤数/轮次效率、失败恢复率、安全违规次数。
  - 成本指标：延迟、各阶段 token 消耗、API 调用次数、费用。
- **离线评测 / 回归**：固定任务集（fixtures）+ 断言判分（文件存在、内容包含、命令退出码、状态字段），对比改动前后通过率与成本；改提示词/换模型前先跑一遍基线。
- **LLM-as-a-Judge**：用强模型按量规打分；注意偏差——位置偏差（交换候选顺序）、长度/冗长偏差、自我偏好；缓解：清晰量规、匿名/换序、成对比较多票、参考标准答案校准。
- **基准测试**：通用 Agent 基准多用模拟环境或真实任务集评估任务完成；具体榜单随时间变化，面试重在讲清「评什么、怎么构造环境」。
- **可观测性（trace）**：一次任务一个 run_id，逐条记录带时间戳的结构化事件：阶段、计划、步骤、工具调用（名/参数/结果摘要）、审批、审核、token、耗时、错误；落盘后可回放、统计、排障。
  - 与 logging 的区别：日志面向人读的文本；trace 字段固定、按 run 聚合，面向回放/统计/前端渲染。
- **线上监控**：错误率、延迟、成本、行为漂移、安全事件；必要时离线回放线上 trace 做回归。

## lank 代码对照

- 已有：`agent/trace.py` 任务轨迹——事件固定字段 `run_id/ts/phase/type/data` 追加写入 `~/.lank/runs/<run_id>.jsonl`，覆盖 run/阶段/计划/步骤/工具调用/审核/token 与耗时；`lank runs list|show [--json]` 回放；`AgentResult.run_id`。
- 已有：`eval_runner.py` + `eval_cli.py` + `evals/smoke.json`——`lank eval` 任务级评测：独立工作区跑 AgentLoop、客观断言（file_exists/file_contains/file_not_contains/command）、通过率/耗时/token 报告、历史报告与上次对比、`--json`
- 已有：`AIClient` token 累计与增量落盘到 `stats.json`；`AgentResult.usage` 分阶段（plan/act/review）token；`lank run` 打印分阶段用量；`tests/test_smoke.py` 131 个离线测试（模块级回归）；`lank web` 把 trace/记忆解释/评测报告可视化（网页直接消费同一批数据）。
- 已有：`logs.py` 文本日志（滚动保留）；`/stats` 使用统计。
- 已有：上下文构成 `llm_request`、记忆召回 `memory_retrieve` 与 `lank memory explain`、工具截断 `tool_truncated`、沙箱拒绝 `sandbox_denied` 等事件均进入 trace。
- 缺口：尚无工具选择/参数准确率的自动指标、LLM-as-judge 评分器；评测任务集仍需扩充成覆盖更多真实场景的回归集；上下文构成的可视化面板待网页阶段消费 `llm_request` 事件。

## 常见误区与追问

- 「单测全绿就说明 Agent 好用」——单测只能证明模块行为不回归，Agent 端到端效果要靠任务级评测集量化。
- 「用 GPT 给答案打分就客观了」——LLM judge 有位置/长度/自偏好偏差，需要量规、换序、校准。
- 「日志够多了不需要 trace」——日志难以按 run 聚合回放，也不能直接驱动前端时间轴与统计。

## 参考来源

`yupi-ai-route`、`hello-agents`、`hello-agents-interview`、`ms-agents-beginners`
