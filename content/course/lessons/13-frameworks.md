## 为什么学这一关

面试官常问：「为什么不用 LangGraph？」「CrewAI 和 AutoGen 有什么区别？」背概念没用，关键是要能把「手写的每一个机制」和「框架替你做了什么」对齐起来，说出取舍。

## 核心知识

### 1. 手写 vs 框架

- **手写循环**（如 lank）：机制透明，每一处上下文、预算、安全边界都可控；代价是状态持久化、并发、恢复、生态都要自己补。
- **框架**：把状态图、检查点、中断、追踪、编排抽象好；代价是抽象成本、调试链路更长、升级受制于人。
- 两者机制等价：**请求 → 工具调用 → 观察回填 → 再请求**。

### 2. LangGraph 的核心概念与 lank 对照

| LangGraph | 做什么 | lank 的对应物 |
|-----------|--------|---------------|
| `StateGraph`（节点 + 边 + 条件边） | 显式状态机 | `AgentLoop.run()` 的阶段流转 |
| `Checkpointer` | 每步持久化快照，可恢复/回溯 | `agent/checkpoint.py` + `resume` |
| `interrupt` | 暂停等人工输入后继续 | `agent/interaction.py` 的确认点 |
| `recursion_limit` | 防图无限循环 | `max_plan_steps / max_review_rounds` 等 |
| LangSmith / 流式事件 | 可观测与追踪 | `agent/trace.py` 事件流 |

lank 目前做到「恢复」，没有做任意历史时间点的时间回溯；这就是如实回答边界。

### 3. 多智能体框架怎么选

- **CrewAI**：角色（role/goal）+ 任务（Task）+ Crew，流程偏配置化（顺序/层级），适合职责清晰的调研、写作、内容流水线。
- **AutoGen / AG2**：可对话 Agent 与群聊，多方互相发消息协商，适合研究型协作；控制流较隐式，成本与调试要额外治理。
- **OpenAI Agents SDK**：Agent + Runner 循环 + Handoffs 转交 + Guardrails 校验 + Sessions 记忆 + tracing，贴近原生 Function Calling，抽象轻。
- **LangGraph 多 Agent**：把子 Agent 建模成图/子图，控制流最显式，适合需要严格编排与审计的场景。
- **低代码平台（Dify / Coze 等）**：节点编排 + 内置知识库，适合快速验证和运营；复杂状态、细粒度上下文与版本化受平台约束。

### 4. 选型判断标准

1. 是否需要**显式状态图**、人工中断、断点恢复？
2. 是否需要**多角色编排**，还是单 Agent + 工具就够？
3. 是否需要接入团队现有的**可观测、评测与部署体系**？
4. 团队是否能承担抽象成本与调试成本？
5. 工具协议、上下文治理、安全与评测这些**框架无关的工程要素**是否齐全？

### 5. 面试答法模板

先给判断标准 → 再讲两种做法取舍 → 最后落到自己的项目：「lank 手写是为了把机制做透，并用同构概念对齐 LangGraph；生产里会按需迁移而不是重写。」

## lank 源码对照

- `lank/agent/loop.py`：等价于图的状态流转与终止条件。
- `lank/agent/checkpoint.py` / `lank/resume_cli.py`：Checkpointer 语义。
- `lank/agent/interaction.py`：中断与审批。
- `lank/agent/trace.py`：事件追踪。
- `content/concepts/frameworks.md`：本关的延伸概念卡。

## 一句话记住

**先答判断标准，再谈取舍，最后落到自己的映射**——「用了什么框架」不如「知道框架替你做了什么」。
