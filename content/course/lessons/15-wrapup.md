# 项目收尾：导出、跑起来，再讲成一段经历

恭喜你走到最后一步。14 个模块都已经写完并通过隐藏测试，现在做三件事：**把项目拿到本地跑起来**、**对照 lank 看清还能往哪长**、**把这段经历讲清楚**。

## 第一步：导出并运行你的 mini-lank

1. 回到搭建路线首页，点「下载项目 zip」——未完成的模块会自动用参考实现补齐，`PROGRESS.md` 会标出哪些文件是你自己写的；
2. 解压后进入 `mini-lank/`，运行：

```bash
python run.py --demo --workspace ./demo_workspace
```

正常会看到类似输出：

```
状态: done | 回答: 2 + 3 * 4 = 14，已写入 notes/result.txt 并读回确认。
步数: 4 | 工具调用: 3
轨迹: {'tool_calls': 3, 'steps_done': 1, 'success': True, 'aborted_reason': '', 'total_tokens': 0}
```

同时 `demo_workspace/notes/result.txt` 被写出，内容为 `14`。再试一次 `--approval deny`：`write_file` 会被拒绝，文件不会生成——审批门真的在工作。

3. 可选：把 `cli.py` 里的 `demo_llm()` 换成真实模型适配器（见第 13 步讲义），就得到一个能联网工作的最小 Agent。

## 第二步：从 mini-lank 看 lank 的全貌

mini-lank 不是玩具替代品，而是 lank 的骨架缩影——每个文件在 lank 里都有对应的完整版：

| mini-lank 模块 | 你实现了什么 | 对应的 lank 源码 | lank 多了什么 |
|---|---|---|---|
| `config.py` | 默认值 ← 环境变量 ← overrides | `lank/config.py` | 完整配置项、用户配置持久化 |
| `types.py` | final / tool 决策规范化 | `lank/agent/types.py` + `ai_client.py` | 真实 API 的消息/工具调用结构、usage 解析 |
| `context.py` | 历史裁剪 + 消息组装 | `lank/agent/context.py`、`ai_client.py` | 上下文构成记录、工具输出截断、按阶段工具裁剪 |
| `tools/__init__.py` | 参数校验、审批、错误分类 | `lank/tools/__init__.py`、`errors.py` | timeout / retryable / readonly / idempotent 元数据、幂等缓存、重试、审计事件 |
| `tools/builtin.py` | 计算器、读写文件、路径沙箱 | `lank/tools/file_ops.py`、`cmd_exec.py` | 命令白名单、工作区沙箱配置、不可信内容标记、多类内置工具 |
| `memory.py` | 三维加权 top_k | `lank/memory/retriever.py`、`store.py`、`summarizer.py` | 四层持久化、可解释 `explain`、向量增强、注入封顶、遗忘 |
| `kb.py` | 切块 + 2-gram 检索 + 拒答 | `lank/kb.py`、`kb_eval.py`、`tools/kb_tools.py` | 段落优先切块、可选向量混合、引用、Hit@k / MRR / NDCG 评测 |
| `agent/trace.py` | TraceRecorder + 汇总 | `lank/agent/trace.py`、`runs_cli.py` | jsonl 落盘、`lank runs` 回放、ContextVar 传递 |
| `agent/budget.py` | 三维预算检查 | `lank/agent/budget.py`、`resilience.py` | 运行级预算、配额、限流、熔断 |
| `agent/checkpoint.py` | 续跑步骤预处理 | `lank/agent/checkpoint.py`、`resume_cli.py` | 状态落盘、`lank resume` 真正续跑 |
| `resilience.py` | 重试 + 三态熔断 | `lank/resilience.py`、`ai_client.py` | 熔断按模型维度、fallback 粘性切换、结构化输出降级 |
| `agent/loop.py` | ReAct 工具循环 + 预算 + 轨迹 | `lank/agent/loop.py`、`ai_client.py`、`agent/planner.py` | PLAN → ACT → REVIEW 状态机、验收标准前置、审核迭代、无进展早停、HITL |
| `cli.py` | build_agent + main | `lank/cli.py`、`runner.py` | 多命令 CLI、TUI、交互回调、MCP / Skill / Subagent 注册 |
| `eval.py` | 断言 + 通过率报告 | `lank/eval_runner.py`、`eval_cli.py` | 报告落盘与历史对比、命令断言、独立工作区 |

把这张表读一遍，你就知道「lank 的每个特性是为了解决 mini-lank 里哪个具体缺口」。面试时被追问细节，也能顺着这张表把话题引到自己熟悉的地方。

## 第三步：项目长大以后——MCP、Subagent 与 Skill

mini-lank 只有三个内置工具。真实 Agent 项目继续长大，会遇到三类扩展需求，对应三种不同的机制：

### MCP：把「连接」标准化

- **Host / Client / Server**：Host 是你的 Agent 应用；Client 是 Host 里负责连接某个 Server 的组件（一个 Server 一个 Client）；Server 是外部能力提供方；
- **暴露三种能力**：Tools（可调用的函数）、Resources（可读取的数据/文档）、Prompts（提示词模板）；
- mini-lank 如果接 MCP：在 `build_agent` 里启动 MCP client（stdio JSON-RPC：`initialize` → `tools/list` 分页 → `tools/call`），把远端工具以 `mcp__<server>__<tool>` 的名字注册进 `ToolRegistry`，审批策略默认设为需要确认，返回内容标记为不可信输出；
- lank 的 `lank/mcp_client.py` 就是这样实现的（目前仅 stdio）。

### Subagent：把「上下文」隔离出去

- 主 Agent 把一段独立子任务交给子 Agent，子 Agent 在**独立的上下文**里多轮调用工具，只把最终结论回传给主 Agent；
- 好处：主上下文不被中间过程撑爆、子任务可以并行、职责清晰；
- 工程上必须限制：**最大深度**（防止无限递归）、子 Agent 不能再创建子 Agent、**排除控制类工具**（不能提交计划/重置任务）、工具集白名单、预算独立；
- lank 的 `lank/tools/subagent_tools.py` 是现成实现。

### Skill：把「流程」做成可加载的说明书

- Skill 是 `SKILL.md`（说明 + 何时使用）加可选 `references/` 资料；启动时只把**名字和简介**放进提示词（一级索引），模型认为需要时再读完整 `SKILL.md`（二级加载），需要细节时再读 references（三级）——这就是**渐进式披露**；
- 与 MCP 的区别：MCP 连接外部工具，Skill 是本地流程知识；与程序性记忆的区别：程序性记忆是任务成功后自动沉淀的，Skill 是人工编写、版本化管理的；
- lank 的 `lank/skills.py` + `lank/tools/skill_tools.py` 实现了三级加载与路径校验。

### 用一句话区分

> FC 是机制，MCP 是连接，Skill 是流程，Subagent 是隔离执行，程序性记忆是自动沉淀。

多智能体不是免费的：它引入通信开销、状态一致性、调试难度与成本放大。单 Agent + 好工具 + 好上下文能解决时，不要上多 Agent。

## 第四步：手写还是框架

| 维度 | 手写（mini-lank / lank） | 框架（LangGraph / CrewAI / AutoGen / Agents SDK） | 低代码（Dify / Coze） |
|---|---|---|---|
| 控制力 | 完全可控，每一行都能改 | 受框架抽象约束，需理解其状态模型 | 最低，受平台能力边界限制 |
| 上手速度 | 慢，需要自己写循环/工具/观测 | 快，现成组件 | 最快，可视化编排 |
| 适合 | 学习原理、定制深、需要长期演进 | 团队协作、需要状态图/中断/恢复/多 Agent | 快速验证、业务人员自助 |

LangGraph 概念映射：`StateGraph` ↔ 循环状态机；`Checkpointer` ↔ checkpoint；`interrupt` ↔ HITL；条件边 ↔ 工具循环分支；`recursion_limit` ↔ max_steps；trace 平台 ↔ TraceRecorder。

**面试答法**：先给判断标准（是否需要显式状态图、中断恢复、多 Agent 编排、观测平台），再讲取舍，最后落到「我自己手写过 mini-lank，所以用框架时知道它在替我做什么、哪里可能不够用」。

## 第五步：3 分钟项目介绍模板

> 我为了把 Agent 的机制吃透，按「先立骨架、再逐层填代码」的方式用纯标准库写了一个 mini-lank，最后用脚本化 Mock 模型做离线验收。
>
> **问题与目标**：单次调用模型只是问答，要让模型能多轮调用工具、又可控可测，需要一套运行骨架。
>
> **架构**：入口 cli 读配置、建工具注册表与轨迹记录器；核心循环 run_agent 负责拼上下文、请求模型、规范化决策、执行工具并把观察回填；旁挂预算、断点恢复、重试熔断；模型层只暴露 complete 一个接口，所以能离线换成 Mock 模型。
>
> **关键取舍**：
> - 模型决策在入口规范成 final / tool 两种，循环只认契约；
> - 工具全局走注册表：schema 校验 → fail-closed 审批 → 错误结构化回填，工具永远不把异常甩给循环；
> - 文件操作走 realpath + commonpath 沙箱，计算器用 AST 不用 eval；
> - 循环每个出口都发 trace 事件，预算在每轮开头检查，超限干净中止；
> - 评测用固定任务集 + 断言，单条失败不拖垮整批。
>
> **验证**：14 个模块 80 条隐藏断言全部通过；离线 demo 跑通「计算 → 写出结果文件 → 读回 → 回答」；人工检查了审批 deny 时文件不落盘。
>
> **后续扩展**：接真实模型只需在适配器里包上重试熔断；再往上会按需接 MCP 扩展外部工具、用 Subagent 隔离上下文、用 Skill 沉淀流程，并对照 LangGraph 的 checkpointer / interrupt 迁移成熟能力。

讲的时候记住结构：**问题 → 设计 → 取舍 → 证据**。每一层都能指到具体文件和测试，而不是背概念。

## 最后：对照 lank 还能补的课

- 读 `lank/agent/loop.py`：看 PLAN / ACT / REVIEW 三阶段状态机、验收标准前置与审核迭代，理解「单循环 ReAct」和「计划-执行-审核」的差别；
- 读 `lank/ai_client.py`：真实模型接入、结构化输出降级链、fallback 粘性切换、缓存 token 统计；
- 读 `lank/mcp_client.py` 与 `lank/skills.py`：把协议与渐进披露真正跑起来；
- 跑一遍 `lank eval` 与 `lank runs show`：看完整项目的轨迹与评测报告长什么样。

## 面试自测（对应八股）

1. **MCP 的 Host / Client / Server 与三种能力？** Host 是 Agent 应用，Client 连接单个 Server，Server 提供 Tools / Resources / Prompts；传输层本仓库实现的是 stdio。
2. **FC / MCP / Skill / Subagent / 程序性记忆的边界？** 见上文「一句话区分」。
3. **多智能体的优势与复杂性？** 上下文隔离、并行、专业化；但通信开销、一致性与调试更难、成本更高。
4. **Subagent 工程上要限制什么？** 深度、并发、工具白名单（排除控制工具）、上下文与输出长度、预算。
5. **Skill 的渐进式披露？** 索引（名称+简介）→ SKILL.md 正文 → references，按需加载省 token。
6. **手写 vs 框架怎么答？** 判断标准 → 取舍 → 自己手写过的证据 → 框架映射（StateGraph / Checkpointer / interrupt / recursion_limit / trace）。
7. **迁移/评估新框架核对什么？** 状态与中断语义、持久化与恢复、工具/权限模型、可观测与评测集成、模型适配与降级、社区与维护成本；用一个小任务做端到端验证。

## 对照 lank 源码

- `lank/mcp_client.py`、`lank/mcp_cli.py`
- `lank/tools/subagent_tools.py`
- `lank/skills.py`、`lank/tools/skill_tools.py`
- `lank/agent/toolset.py`、`lank/agent/checkpoint.py`

## 一句话记住

**先手写一遍 mini-lank，再去看任何框架：你会有自己的判断标准，而不是只记住名词。**
