# 项目收尾：导出、跑起来，再讲成一段经历

> 第 15 步（阅读收尾）：14 个模块都已写完，现在把项目拿到本地跑起来，并把这段经历讲清楚。

## 第一步：导出并运行你的 mini-lank

1. 回到搭建路线首页，点「下载项目 zip」——未完成的模块会用参考实现补齐，`PROGRESS.md` 标出哪些文件是你自己写的；
2. 解压后进入 `mini-lank/` 运行：
   ```bash
   python run.py --demo --workspace ./demo_workspace
   ```
   正常输出类似：
   ```text
   状态: done | 回答: 2 + 3 * 4 = 14，已写入 notes/result.txt 并读回确认。
   步数: 4 | 工具调用: 3
   轨迹: {'tool_calls': 3, 'steps_done': 1, 'success': True, 'aborted_reason': '', 'total_tokens': 0}
   ```
3. 再试一次 `--approval deny`：`write_file` 会被拒绝，`notes/result.txt` 不会生成——审批门在工作。

## 第二步：从 mini-lank 看 lank 的全貌

mini-lank 是 lank 的骨架缩影，每个文件在 lank 里都有完整版：

| mini-lank 模块 | 你实现了什么 | lank 里多了什么 |
|---|---|---|
| `config.py` | 默认值 ← 环境变量 ← overrides | 完整配置项、用户配置持久化 |
| `types.py` | final / tool 决策规范化 | 真实 API 消息/工具结构、usage 解析 |
| `context.py` | 历史裁剪 + 消息组装 | 上下文构成记录、工具输出截断、按阶段裁工具 |
| `tools/__init__.py` | 校验、审批、错误分类 | timeout / retryable / readonly / idempotent 元数据、幂等缓存、重试 |
| `tools/builtin.py` | 计算器、读写、路径沙箱 | 命令白名单、不可信内容标记、更多内置工具 |
| `memory.py` | 三维加权 top-k | 四层持久化、可解释 explain、向量增强、遗忘 |
| `kb.py` | 切块 + 2-gram 检索 + 拒答 | 段落切块、引用、Hit@k / MRR / NDCG 评测 |
| `agent/trace.py` | TraceRecorder + 汇总 | jsonl 落盘、`lank runs` 回放 |
| `agent/budget.py` | 三维预算 | 运行级预算、配额、限流、熔断 |
| `agent/checkpoint.py` | 续跑预处理 | 状态落盘、`lank resume` 真正续跑 |
| `resilience.py` | 重试 + 三态熔断 | 按模型维度熔断、fallback 切换、结构化输出降级 |
| `agent/loop.py` | ReAct 循环 + 预算 + 轨迹 | PLAN→ACT→REVIEW 状态机、验收标准、HITL |
| `cli.py` | build_agent + main | 多命令 CLI、TUI、MCP / Skill / Subagent 注册 |
| `eval.py` | 断言 + 通过率 | 报告落盘与历史对比、命令断言 |

## 第三步：项目长大以后——MCP、Subagent 与 Skill

| 机制 | 解决什么 | 一句话 |
|---|---|---|
| **MCP** | 把「连接」标准化 | Host（应用）/ Client（连一个 Server）/ Server（提供 Tools / Resources / Prompts）；stdio JSON-RPC：initialize → tools/list → tools/call；远端工具以 `mcp__<server>__<tool>` 注册，默认要审批、输出视为不可信 |
| **Subagent** | 把「上下文」隔离出去 | 子任务在独立上下文里多轮调用工具，只回传结论；必须限制深度、不能再创建子 Agent、排除控制类工具、白名单、独立预算 |
| **Skill** | 把「流程」做成说明书 | `SKILL.md` + `references/`，渐进式披露：先只放名字和简介，需要时再读正文、再读参考资料 |

> 区分：**FC 是机制，MCP 是连接，Skill 是流程，Subagent 是隔离执行，程序性记忆是自动沉淀。**

多 Agent 不是免费的：通信开销、状态一致性、调试难度、成本放大。单 Agent + 好工具 + 好上下文能解决时，不要上多 Agent。

## 第四步：手写还是框架

| 维度 | 手写（mini-lank / lank） | 框架（LangGraph 等） | 低代码（Dify / Coze） |
|---|---|---|---|
| 控制力 | 完全可控 | 受框架抽象约束 | 最低 |
| 上手速度 | 慢 | 快 | 最快 |
| 适合 | 学习原理、深度定制 | 团队协作、状态图/中断/多 Agent | 快速验证 |

LangGraph 映射：`StateGraph` ↔ 循环状态机、`Checkpointer` ↔ checkpoint、`interrupt` ↔ HITL、条件边 ↔ 工具分支、`recursion_limit` ↔ max_steps。

面试答法：先给判断标准 → 讲取舍 → 落到「我手写过 mini-lank，知道框架在替我做什么、哪里可能不够用」。

## 第五步：3 分钟项目介绍模板

> 我用纯标准库写了一个 mini-lank，按「先立骨架、再逐层填代码」搭起来，用 Mock 模型做离线验收。
>
> **问题**：单次调用模型只是问答；要让模型多轮调工具、又可控可测，需要一套运行骨架。
> **架构**：`cli` 读配置、建工具注册表和轨迹记录器；`run_agent` 拼上下文、请求模型、规范化决策、执行工具并把观察回填；旁挂预算、断点恢复、重试熔断；模型层只暴露 `complete`，可离线替换。
> **取舍**：决策入口规范成 final/tool 两种契约；工具统一走注册表（校验 → fail-closed 审批 → 错误结构化回填）；文件走 realpath + commonpath 沙箱、计算器用 AST 不用 eval；循环每个出口都发 trace 事件、每轮开头查预算；评测用固定任务集 + 断言。
> **验证**：14 个模块 80 条隐藏断言通过；离线 demo 跑通「计算 → 写文件 → 读回 → 回答」；`--approval deny` 时文件不落盘。

讲的时候记住：**问题 → 设计 → 取舍 → 证据**，每一层都能指到具体文件。

## 面试自测

1. **MCP 的 Host / Client / Server 与三种能力？** Host 是 Agent 应用，Client 连接单个 Server，Server 提供 Tools / Resources / Prompts；本仓库实现的是 stdio 传输。
2. **FC / MCP / Skill / Subagent / 程序性记忆的边界？** 见上面「一句话区分」。
3. **多智能体的优势与复杂性？** 上下文隔离、并行、专业化；但通信开销、一致性、调试与成本都更难。
4. **Subagent 工程上要限制什么？** 深度、并发、工具白名单（排除控制工具）、上下文与输出长度、预算。
5. **Skill 的渐进式披露？** 索引（名称+简介）→ SKILL.md 正文 → references，按需加载省 token。
6. **手写 vs 框架怎么答？** 判断标准 → 取舍 → 手写过的证据 → 框架映射。
7. **迁移新框架核对什么？** 状态与中断语义、持久化与恢复、工具/权限模型、可观测与评测集成、模型适配与降级、社区与维护成本；用一个小任务端到端验证。

## 一句话记住

**先手写一遍 mini-lank，再看任何框架：你会有自己的判断标准，而不是只记住名词。**
