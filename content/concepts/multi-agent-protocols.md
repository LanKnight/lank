# 多智能体、协议与运行时

> 主题：多智能体与协议 ｜ 难度：进阶~高级 ｜ 关联代码：`lank/mcp_client.py`、`lank/mcp_cli.py`、`lank/agent/toolset.py`、`lank/tools/__init__.py`（lank 为单 AgentLoop；多智能体与 Skill 仍为后续规划） ｜ 更新：2026-12-18

## 一句话

多智能体通过分工与上下文隔离解决单个 Agent 难以消化的长任务，但会引入协调与成本代价；MCP / A2A / Skills 是让 Agent 连接外部工具、协作与复用流程的标准与封装；Harness/Runtime 则是包在模型外面的运行基础设施。

## 核心要点

- **多智能体模式**：
  - 编排者-执行者（Orchestrator-Workers）：主 Agent 拆任务分派给子 Agent，汇总结果。
  - Sub-Agent：子任务独立上下文执行，只回传摘要（上下文隔离是核心收益）。
  - Handoff：在多个专业 Agent 之间移交控制权。
  - 代价：协调开销、上下文在交接中丢失、错误沿链路传播、延迟与 token 成本上升、调试更难；**不是 Agent 越多越好**。
- **协议与封装**：
  - **MCP（Model Context Protocol）**：Host 应用内的 Client 连接外部 Server；Server 暴露 Tools / Resources / Prompts 三种能力；传输支持 stdio 与 Streamable HTTP。
  - **Agent Skills**：用 `SKILL.md` 等封装可复用的专业知识与流程，渐进式披露、按需加载。
  - **A2A**：不同团队/框架的 Agent 互相发现与协作的协议。
  - **AGENTS.md**：给 AI 编程工具的项目说明规范。
  - 边界：Function Calling 是模型输出调用请求的原生机制；MCP 是工具连接协议；Skill 是可复用流程包；Workflow 是固定编排；Sub-Agent 是分工执行单元——实际项目常组合使用。
- **运行时与 Harness**：
  - 分层：Agent Loop（调度）、Runtime（会话/线程/持久化/流式）、Harness（工具注册、上下文管理、状态检查点、沙箱隔离、可观测、部署集成）。
  - 长时任务需要：断点恢复、进度持久化、跨上下文协作、代码执行沙箱、权限与审计。
- **常见框架**：LangChain（模型/工具抽象）与 LangGraph（StateGraph、Checkpointer、interrupt 中断与恢复）；LangChain4j / Spring AI（Java 生态）；OpenAI Agents SDK / CrewAI / AutoGen 等。选型先问「是否真的需要框架」，简单场景原生 API + 轻量循环更可控。

## lank 代码对照（现状与缺口）

- 现状：单 AgentLoop（分类 → PLAN → ACT → REVIEW），29 个内置工具 + 动态 MCP 工具、自定义四层记忆、trace 回放、断点恢复、任务预算、工作区沙箱与外部内容不可信标记。
- 教学价值：lank 已经是一个「轻量 Harness」雏形——包含循环调度、工具注册与校验、上下文预算、记忆、确认门、可观测 trace、checkpoint 与外部内容边界。
- MCP 客户端已实现（`lank/mcp_client.py`）：stdio 传输 JSON-RPC 2.0（initialize → initialized → tools/list 分页 → tools/call），把外部 Server 的 Tools 注册为 `mcp__<server>__<tool>`，仅在 ACT 阶段下发、默认需确认、输出按不可信标记；`annotations` 映射只读/幂等/破坏性元数据；`lank mcp list|tools` 可查看。
- Subagent 已实现（`lank/tools/subagent_tools.py`）：`subagent(task)` 在独立上下文运行子任务（只传 task，不共享父对话），只回传摘要与统计；工具集排除递归委派/计划/审核/提问工具；走父级 Interaction 审批、共享任务预算/用量；`subagent_max_depth`（默认 1）深度护栏与 `subagent_result_max_chars` 摘要上限；trace 写 `subagent_start/end`。边界：同步串行调用（未做并行多子智能体与 Handoff），摘要会丢失细节。
- Skill 式流程已实现（`lank/skills.py` + `lank/tools/skill_tools.py`）：`~/.lank/skills/<名>/SKILL.md`（frontmatter `name/description/tags` + 正文），系统提示词仅注入技能索引（PLAN/EXEC/SUBAGENT/默认聊天），模型按需调用 `load_skill(name)` 渐进加载正文，并用 `load_skill(name, reference="references/xxx.md")` 读取技能目录下的附带引用文件（二级按需加载，跳过二进制/超大文件）；`skill_max_chars` 限制；路径防穿越/符号链接逃逸；`lank skill list|show [--reference]` 可管理；trace 写 `skill_load`。与程序性记忆区别：Skill 是用户显式编写的流程指引，程序性记忆是成功任务自动沉淀的步骤摘要。
- 后续可扩展：
  - MCP 扩展：Streamable HTTP 传输、Resources/Prompts 读取、`tools/list_changed` 热更新。
  - 多智能体进阶：并行子智能体、Handoff、子智能体独立模型/预算；团队共享技能库与技能版本管理。
  - 配套教学：在网页里做「工具按需加载 / 上下文隔离 / 多 Agent 成本」实验。

## 常见误区与追问

- 「多 Agent 一定比单 Agent 强」——只有在任务可分工、需要上下文隔离或并行时才值得；否则成本翻倍且更不稳定。
- 「MCP 就是 Function Calling 的别名」——不是；Function Calling 是模型侧的调用输出格式，MCP 是 Host/Client/Server 间的工具与资源协议。
- 「Skill 和 MCP 有什么区别？」——Skill 封装「怎么做」的指引与流程（渐进加载），MCP 连接「能做什么」的外部工具/数据。
- 「Agent Harness 是什么？」——模型之外的那层运行工程：循环调度、工具注册与执行、上下文管理、状态持久化、沙箱、观测与恢复。

## 参考来源

`yupi-ai-route`、`hello-agents`、`hello-agents-interview`、`ms-agents-beginners`、`langchain-academy`
