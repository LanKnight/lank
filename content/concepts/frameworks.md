# Agent 框架对比与选型

> 主题：框架与选型 ｜ 难度：进阶 ｜ 关联代码：`lank/agent/loop.py`、`lank/agent/checkpoint.py`、`lank/agent/interaction.py`、`lank/agent/trace.py`、`lank/tools/subagent_tools.py`、`lank/mcp_client.py` ｜ 更新：2026-12-18

## 一句话

框架不是能力本身：ReAct 循环、工具调用、状态机、检查点、审批与可观测这些**机制**才是；手写一遍（如 lank）是为了理解机制，再用框架时能判断它替你做了什么、代价是什么。

## 核心要点

- **手写 ReAct / Function Calling 循环**：
  - 组成：模型请求 → 解析 tool_calls → 执行工具 → 追加 tool 消息 → 循环直到无工具调用或触发终止条件。
  - 优点：零框架依赖、每一处 token/上下文/安全都可控（lank 的按阶段裁剪工具、终结型工具、单步字符预算都属于这一层）；缺点是状态持久化、并发、断点恢复要自己补。
  - 适合：学习、受控的垂直场景、想深度定制上下文与安全边界的生产工具。
- **LangChain / LangGraph**：
  - LangChain 提供模型、提示词模板、Retriever、Tool 等组件抽象；LangGraph 把 Agent 建成**图**：节点（函数/模型调用）+ 边（普通边/条件边）+ 共享 State。
  - 关键机制：`StateGraph` 显式状态、`Checkpointer` 持久化每一步快照（支持恢复与时间回溯）、`interrupt` 暂停等人工输入（HITL 原生支持）、`recursion_limit` 控制最大步数、流式事件与 LangSmith 可观测。
  - 对照 lank：`AgentLoop` 的 `分类→PLAN→ACT→REVIEW` 等价于一张固定状态图；`checkpoint.py` 对应 Checkpointer；`interaction.py` 对应 `interrupt`；`trace.py` 对应 LangSmith 的 trace 事件流；`max_*` 对应 recursion/step 上限。
  - 适合：需要显式状态机、人工审批、断点恢复、多分支工作流的生产应用。
- **多智能体 / 角色协作框架**：
  - CrewAI：以 `Agent(role/goal)` + `Task` + `Crew` 组织角色协作，流程（顺序/层级）偏配置化，上手快，适合内容生成、调研等职责分工清晰的任务。
  - AutoGen / AG2：以「可对话 Agent」与群聊为核心，多 Agent 互相发消息协商，适合需要对话式协作/代码执行的研究型场景；控制流较隐式，成本和调试需要额外治理。
  - OpenAI Agents SDK：`Agent` + `Runner`（循环）+ `Handoffs`（转交）+ `Guardrails`（输入输出校验）+ `Sessions`（记忆）+ tracing；抽象轻、贴近原生 Function Calling。
  - LangGraph 多 Agent：把多 Agent 建模为图上的子图/节点，控制流最显式，适合需要严格编排与审计的场景。
  - 对照 lank：`subagent` 工具是「单层、上下文隔离、只回传摘要」的最小委派，没有 handoff 与持久群聊；这样成本与调用边界更可控，但复杂协作能力有限。
- **低代码平台（Dify / Coze / 阿里百炼等）**：可视化编排节点、内置知识库与工具市场，适合快速验证与业务人员自助；代价是细粒度上下文/状态/评测受平台约束，复杂逻辑与版本化不如代码可控。面试定位：原型验证与运营场景可用，核心链路仍常回到代码。
- **框架无关的工程要素（选型时逐项核对）**：
  - 工具协议：是否支持 MCP、工具 schema 校验、超时/重试/幂等元数据；
  - 上下文治理：裁剪、压缩、记忆检索可解释性、token 预算；
  - 可观测与评测：事件 trace、耗时/tokens 归因、固定任务集回归；
  - HITL 与安全：审批点、工作区沙箱、外部内容不可信标记、限流/配额；
  - 持久化与恢复：checkpoint、幂等重放、任务级超时。
- **面试怎么答「为什么不用/为什么用框架」**：
  - 先给判断标准：任务是否需要显式状态图、人工中断、断点恢复、多智能体编排、团队已有观测体系；
  - 再说取舍：框架省去基础设施，但引入抽象成本与「黑盒」；手写可控但与代码耦合、要自己保证可靠性；
  - 最后落到自己的项目：lank 手写是为了把机制做实，并用与框架同构的概念（状态机/checkpoint/interrupt/trace）对齐，迁移到 LangGraph 时能一一映射。

## lank 代码对照

- `lank/agent/loop.py`：`AgentLoop.run()` 手写状态机（分类/PLAN/ACT/REVIEW/迭代/预算中止），审核不通过按 `new_steps` 追加步骤；阶段裁剪见 `agent/toolset.py`。
- `lank/agent/checkpoint.py` + `resume_cli.py`：运行中每一步后写 `<run_id>.state.json`，`AgentLoop.resume()` 用新 run 接续旧 run 剩余步骤——对应 LangGraph Checkpointer 的恢复语义（这里只做「恢复」，没做任意历史时间点回溯）。
- `lank/agent/interaction.py`：`Interaction` 抽象（`CallbackInteraction` / `AutoInteraction` / `QueuedInteraction`）对应 `interrupt` / HITL；审批写入 trace `approval` 事件。
- `lank/agent/trace.py` + `runs_cli.py`：结构化事件流 `~/.lank/runs/<run_id>.jsonl`，可回放与汇总（阶段耗时/分阶段 token/工具调用/中止原因），是框架中立的可观测层。
- `lank/tools/subagent_tools.py`：单层子智能体（独立上下文、只回传摘要、深度护栏、父级审批共享），对应最小化的委派/子图能力。
- `lank/mcp_client.py`：接入外部工具的标准协议，说明「工具来源」可以与「Agent 框架」解耦。
- 边界：没有图式编排 DSL、没有多 Agent 群聊/handoff、没有并行分支与人工编辑节点；定位是「机制清晰的最小实现」，不是框架替代品。

## 常见误区与追问

- 「用了 LangGraph / CrewAI 就是多智能体」——不是；框架只是承载方式，核心仍是任务是否真的需要多个角色、上下文如何隔离、失败如何收敛。
- 「手写循环不如框架」——手写和框架在机制上等价；框架的价值在状态持久化、中断恢复、生态与可观测集成，不在「会调工具」。
- 「框架越重能力越强」——抽象越多，调试与成本归因越难；选型优先看控制流是否显式、状态能否恢复、观测是否够用。
- 追问：要上生产你会怎么演进 lank？——先保留事件 trace 与 checkpoint 的数据契约，再按需把 `AgentLoop` 映射到 LangGraph 的 StateGraph（节点=阶段，边=确认/审核分支，checkpointer=state），把 `interaction` 换成 `interrupt` 恢复，而不是推倒重写。
- 追问：怎么快速评估一个新框架？——用同一组小任务（写文件、多步检索、审批拒绝、恢复续跑）跑通，检查它是否记录完整 trace、能否恢复、错误是否可读、退出是否清理资源。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`langchain-academy`、`anthropic-building-effective-agents`、`awesome-agentic-ai-zh`
