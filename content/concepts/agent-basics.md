# Agent 基础与架构

> 主题：Agent 基础 ｜ 难度：入门 ｜ 关联代码：`lank/agent/loop.py`、`lank/agent/prompts.py`、`lank/agent/types.py`、`lank/agent/interaction.py` ｜ 更新：2026-12-18

## 一句话

Agent 是在循环中自主决定下一步、调用工具并观察结果，朝着目标推进直到结束条件成立的系统；常概括为「LLM（大脑）+ 规划/控制循环 + 工具（手脚）+ 记忆」。

## 核心要点

- **四大组成**：
  - 大脑：模型选择 + 系统提示词 + 输出契约（文本或结构化调用）+ 工具声明；模型只负责「想」，不直接碰外部系统。
  - 规划/控制循环：决定下一步做什么、做到什么程度停、失败怎么办。
  - 工具：真正执行动作（读写文件、执行命令、调 API、查数据库）。
  - 记忆：当前上下文里的工作状态，以及上下文之外的长期信息。
- **Workflow 与 Agent 的边界**：Workflow 的流程由代码固定（提示链、路由、并行、编排者-执行者、评估者-优化者）；Agent 由模型动态决定下一步。能用固定流程/if-else 解决的任务不要 Agent 化——Agent 更贵、更慢、更不稳定。
- **规划的本质三问**：谁来决定下一步？决定的结果长什么样（结构化契约）？决定错了怎么办（终止/重试/补步）？
- **状态机与终止条件**：最大步数/工具轮数、token 与时间预算、重复操作检测、无进展早停、人工介入。没有这些，Agent 容易死循环、重复调用、产生副作用且无法恢复。
- **Human-in-the-Loop（HITL）**：在敏感操作前暂停等确认；在信息不足时向用户提问；在终审环节由人确认交付。

## lank 代码对照

- `Planner.plan_or_answer()`：一次流式请求完成「分类 + 规划」——简单问题直接回答（不进框架），复杂任务调用 `submit_plan` 提交带验收标准的步骤计划。
- `AgentLoop.run()`：`分类 → PLAN → ACT（逐步执行）→ REVIEW（对照验收标准审核，可补步迭代）→ DONE`。
- 验收标准前置：`Plan.review_criteria` + 每个 `Step.acceptance` 在规划时定死，审核阶段逐条核对。
- **终止条件**：`max_plan_steps`、`max_review_rounds`、`max_tool_rounds`、无进展早停、`auto_mode` 自动确认。
- **可插拔交互层（`agent/interaction.py`）**：计划确认、工具审批、向用户提问、终审统一走 `Interaction`；默认 `CallbackInteraction` 包装 TUI/runner 回调（旧行为不变），网页可用 `QueuedInteraction` 排队等待外部回传；审批决策写入 trace 的 `approval` 事件。

## 常见误区与追问

- 误区：把 Agent 当成「更聪明的聊天机器人」——真正的区别是目标驱动 + 工具行动 + 循环控制。
- 追问：为什么 lank 的规划阶段只开放 `submit_plan`/`ask_user`？——按阶段裁剪工具集，既省每次请求重复下发的 schema token，也防止规划阶段越权执行。
- 追问：Workflow 就一定低级吗？——不是，生产里大量场景用固定工作流更可靠可控；Agent 只用于需要动态决策的部分。

## 参考来源

`yupi-ai-route`、`hello-agents`、`anthropic-building-effective-agents`、`ms-agents-beginners`、`csdn-agent-qa`
