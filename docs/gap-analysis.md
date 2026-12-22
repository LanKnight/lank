# LANK 能力与知识点缺口分析

> 日期：2026-12-18
> 目的：以外部 Agent 学习路线与八股考点为对照清单，盘点 lank 现有能力、缺口与优先级，作为「先完善 lank、再把 lank 做成网页教学」的第一步。
> 关联：`docs/learning-roadmap.md`（路线）、`content/`（结构化学习内容，供后续网页直接消费）。

## 0. 对齐结论与范围

- **网页定位（2026-12-18 对齐）**：以 lank 为教具的交互式教学——带学习者操作/拆解 lank 的模块（改提示词、工具、记忆，看轨迹、做实验），不要求学习者从零重写一个 Agent。
- **推进顺序**：先把 lank 本体按缺口补齐（本文件）→ 再把学习内容与交互接到已有站点 `D:\aboutWork\assignment\lankhub` 的学习模块上。
- **lankhub 约束**：本次只做只读调研，**不修改 `D:\aboutWork\assignment\lankhub` 的任何文件**。
- **内容沉淀**：本轮查到的资料与八股已结构化保存到 `content/`（`sources.json`、`concepts/*.md`、`quiz/*.json`），字段契约见 `content/README.md`，后续网页可直接加载。

### 外部对标资料（详见 `content/sources.json`）

| 资料 | 用于什么 |
|------|----------|
| 鱼皮《AI 大模型应用开发学习路线》+ 编程导航 / 面试鸭 / 鱼皮 AI 导航 | 工程学习路线、AI Agent 应用开发考点大纲、经典面试题 |
| Datawhale Hello-Agents（第 1~16 章 + Extra 面试题总结） | 系统性章节结构、Agent 面试题分类 |
| Microsoft AI Agents for Beginners（18 课） | 现代 Agent 工程课节（设计模式、工具、RAG、多 Agent、元认知、生产、协议、上下文、记忆、安全等） |
| Hugging Face AI Agents Course / DeepLearning.AI Agentic AI / LangChain Academy / awesome-agentic-ai-zh | 课程地图与主题交叉验证 |
| Anthropic《Building Effective Agents》《Effective context engineering for AI agents》 | 工作流 vs Agent、上下文工程等高频八股观点 |

### 结论摘要

lank 在 **ReAct 主循环（分类→规划→逐步执行→验收审核→迭代）、工具注册与确认安全、四层记忆、上下文预算与截断、基础可靠性（重试、早停、token 统计）** 上已有扎实骨架（58 个离线测试）。

主要缺口（按优先级）：

- **P0**：可观测 trace 与回放、可插拔交互抽象（HITL）、任务级评测 harness
- **P1**：记忆/上下文可解释性、任务级 token/时间预算与断点恢复、工作区沙箱与提示词注入防护、MCP 客户端
- **P2**：工具级容错元数据、最小 RAG、Subagent、结构化输出与模型回退/路由
- **不纳入代码范围**：模型训练/RLHF/Agentic RL、VLM 原理等，仅保留学习卡片与八股题库

> **进展（2026-12-19）**：P0、P1、**P2 全部落地**；**学习网页按二次反馈重做为「从零搭建 mini-lank」项目搭建路线**（`lank web` 首页：项目进度 + 项目蓝图 + 5 阶段 15 步，14 个代码模块从骨架到装配逐块补全并通过 80 条隐藏断言，收尾导出可运行 zip；无 XP/段位/闯关关卡；资料库与实验室保留概念卡/题库/轨迹/记忆/评测/求职指南）。离线测试 **136 个（11 skipped）**。下方第 1/2 节矩阵为 **初始盘点快照**，最新状态以第 5 节「进展记录」为准；网页先在 lank 仓库内本地审核体验，后续由用户自行合并到 lankhub（本项目不修改 lankhub）。

## 1. 能力缺口矩阵（功能维度）

| # | 能力 | 对标来源 | lank 现状 | 缺口 | 优先级 | 建议补法 / 教学价值 |
|---|------|----------|-----------|------|--------|---------------------|
| 1 | 可观测 trace 与回放 | 鱼皮「评测能力」建议；MS 生产课；Hello-Agents 第 12 章 | 只有 `logs.py` 文本日志 + `AgentCallbacks` 即时回调 + 分阶段 token 统计（`AgentResult.usage`）；无事件持久化、无单步耗时、无任务回放 | 缺 | **P0** | 新增 `agent/trace.py`：`TraceEvent(run_id, ts, phase, type, data)` 追加写 `~/.lank/runs/<run_id>.jsonl`；`lank runs list/show` 回放；网页时间轴直接消费。教学点：ReAct 轨迹、延迟/成本观测 |
| 2 | 交互抽象 / HITL | 鱼皮「Agent 核心原理：Human-in-the-Loop」；MS 人工审批课 | `AgentCallbacks`（`on_plan_confirm`/`on_tool_call`/`on_ask_user`/`on_review_confirm`）直接绑定 TUI/runner 回调；headless 自动放行且无审批记录 | 缺 | **P0** | 抽出 `Interaction` 协议（确认/提问/审批结果可异步），TUI 与 runner 作为适配器，网页用 SSE+HTTP 适配；trace 记录审批事件。教学点：HITL、确认门 |
| 3 | 评测 harness | 鱼皮「评测最能拉开新手与高手差距」；Hello-Agents 第 12 章；MS 评估相关 | 58 个离线单测覆盖模块行为；**没有任务级评测**：无固定任务集、无断言评分、无 pass rate / 工具准确率 / 耗时 / token 对比报告 | 缺 | **P0** | `lank eval <suite>`：任务 fixture + 产物断言（文件存在/内容包含/命令退出码）+ 汇总指标；用于改提示词/换模型回归。教学点：离线评测、回归、指标 |
| 4 | 上下文/成本可解释性 | 鱼皮「上下文工程」；Hello-Agents 第 9 章；MS Context Engineering 课 | 已有：按阶段裁剪工具 schema、终结型工具提前收尾、`max_step_context_chars` 护栏、`smart_truncate`、`planner_history_chars`、分阶段 token | 部分 | P1 | 在 trace 中记录每次请求的上下文构成（system / tools / history / memory / tool results 的字符或估算 token）与裁剪事件；`lank context-report` 或网页面板。教学点：上下文构成与压缩 |
| 5 | 记忆可解释性/调试 | Hello-Agents 第 8 章；鱼皮记忆考点 | 四层记忆齐全、加权检索、去重、遗忘、本地向量可选；但检索打分、命中原因、注入内容未暴露到 UI/事件 | 部分 | P1 | 记忆检索 `explain` 接口 + trace 的 `memory_retrieve` / `memory_inject` 事件；网页「记忆面板」。教学点：检索打分、为什么召回这条 |
| 6 | 任务级预算与超时治理 | 鱼皮工具容错；MS AI Agents in Production | 有轮次/步数/审核上限、`cmd_timeout`、字符预算；**无整任务 token 预算、无任务总超时、无熔断降级** | 部分 | P1 | 新增 `run_max_tokens` / `run_timeout_seconds` 配置，超限发 `run_aborted` 事件并汇总已有产出；教学点：终止条件、成本控制 |
| 7 | 断点恢复 / 幂等 | 鱼皮「Harness / 长任务断点恢复」；Hello-Agents 协议/工程章节 | 执行时把进度追加到工作区 `lank_task_progress.md`；同一进程内可对 BLOCKED 步骤进入 review 补步；**plan 未持久化，进程重启无法续跑**；工具副作用无幂等键 | 部分 | P1 | 持久化 plan + 步骤状态 + run_id（`~/.lank/runs/<run_id>/state.json`），`lank resume <run_id>`；工具元数据加 `readonly`/`idempotent`。教学点：checkpoint、幂等 |
| 8 | 工具生态与 MCP | 鱼皮「协议标准：MCP」；Hello-Agents 第 10 章；MS Agentic Protocols 课 | 23 个内置工具走静态注册表（`tools/__init__.py`）；无 MCP 客户端、无外部工具动态发现/加载 | 缺 | P1 | MCP client adapter：连接 stdio / Streamable HTTP 的 Server，将其 Tools 注册进 lank 工具表（带来源前缀、默认需确认、结果截断）。教学点：MCP 架构、动态工具加载、权限 |
| 9 | 工作区沙箱与提示词注入防护 | 鱼皮「提示词安全 / 间接注入」；MS Securing AI Agents 课 | 已有：危险命令黑名单、白名单（词边界 + 剩余 shell 元字符校验）、确认门 fail-closed；**缺口**：`tools/file_ops._resolve_path` 支持绝对路径与 `..`，文件读写无工作区边界；外部/工具内容未标注为不可信；无注入防护/审计说明 | 部分 | P1 | 可配置工作区 jail（默认限制到 `get_working_dir()`，越界需确认或报错）；外部内容以不可信标记包裹；写入类工具确认 + trace 审计。教学点：最小权限、沙箱、间接注入 |
| 10 | 工具级容错元数据 | 鱼皮「工具调用容错：超时/重试/按错误类型/幂等/熔断」 | 参数校验、结果截断、命令超时/黑名单、API 429/5xx 重试；工具元数据只有 category/danger_level/approval/terminal，缺单工具超时/重试/幂等属性；错误为字符串 | 部分 | P2 | `register_tool` 增加 `timeout`/`retryable`/`readonly`/`idempotent`；`execute_tool` 结构化错误（code/message/hint）。教学点：工具容错设计 |
| 11 | RAG 知识库 | 鱼皮 RAG 学习路线；Hello-Agents 第 8 章；MS Agentic RAG 课 | 只有记忆检索（关键词 + 可选本地向量），没有文档切片/索引/引用溯源链路 | 缺 | P2 | 最小本地 RAG：`kb_ingest`/`kb_search` 工具，复用 `memory/vector.py`；带来源引用。教学点：RAG 全流程、切块、Embedding、Rerank |
| 12 | 多智能体 / Subagent | 鱼皮「多智能体」；Hello-Agents 第 13~16 章；MS Multi-Agent 课 | 单 `AgentLoop`；步骤内工具循环不能分派子 Agent；无 Handoff 概念 | 缺 | P2 | `subagent` 工具：独立上下文执行子任务、只回传摘要；`delegate`/handoff 实验。教学点：上下文隔离、多 Agent 成本与协作 |
| 13 | 模型层能力 | 鱼皮「API 开发：结构化输出 / Prompt Caching / 模型网关」 | OpenAI 兼容客户端（DeepSeek）、模型切换、流式 usage、429/5xx 退避重试、`stream_options` 兼容降级；无 JSON Schema 强制结构化输出、无 prompt cache 用量统计、无备用模型 fallback/路由 | 部分 | P2 | 支持 `response_format`（若供应商支持）、统计 cached tokens、`fallback_model` 失败切换。教学点：结构化输出、缓存命中、降级路由 |
| 14 | 网页教学承载 | 本轮对齐需求；lankhub 只读调研 | 无 Web 服务端；教学内容刚开始沉淀到 `content/` | 缺 | 后续（依赖 lankhub） | 先定内容契约与接口契约；lank 侧做好 trace + 交互抽象后，在 lankhub 内新增学习模块（不改现有功能）。教学点：把以上所有能力变成可视化实验 |

## 2. 知识点（八股）覆盖矩阵

状态：✅ 有完整实现且可对照源码讲解；◐ 部分实现/需补充说明；✗ 暂无代码（先用概念卡 + 题库覆盖）。

| 主题 | 高频考点 | lank 对应 | 状态 | 缺口/说明 |
|------|----------|-----------|------|-----------|
| Agent 基础与架构 | Agent=LLM+记忆+规划+工具；Workflow vs Agent；何时不用 Agent；状态机与终止条件 | `agent/loop.py`、`agent/prompts.py`、`agent/types.py` | ✅ | 补「Workflow vs Agent」「规划本质三问」概念卡（已建） |
| ReAct 与规划 | Thought-Action-Observation；Plan-and-Execute；CoT/ToT/GoT；反思有效性边界；验收标准前置 | `planner.py`、`executor.py`、`reviewer.py` | ✅ | 可加显式 reflection 触发；当前 reviewer 近似 critic |
| 工具调用与设计 | Function Calling 流程；schema/描述；粒度；结果裁剪；工具多时按需加载；容错；幂等；确认门；MCP | `tools/__init__.py`、`toolset.py`、`ai_client.py`、`cmd_exec.py`、`mcp_client.py`、`mcp_cli.py` | ✅ | MCP stdio 客户端已实现（ACT 动态工具/确认/不可信标记/`lank mcp list\|tools`）；缺工具级 timeout/retry 元数据与 MCP HTTP/Resources |
| 记忆系统 | 四层记忆；写入/检索/更新/遗忘；关键词 vs 向量 vs 混合；画像注入 | `memory/*` | ✅ | 缺检索可解释性与可视化 |
| 上下文工程 | 上下文组成；压缩 Compaction；结构化笔记；按需加载；上下文腐烂/污染；历史裁剪；prompt 缓存前缀稳定 | `ai_client.py`、`utils.py`、`planner._trim_history`、`toolset.py` | ◐ | 机制有，缺用量构成视图与「上下文腐烂/注入」防护 |
| 可靠性与安全 | 死循环防护；无进展早停；重试退避；路径沙箱；最小权限；fail-closed；提示词注入 | `loop.py`、`ai_client.py`、`tools/__init__.py`、`cmd_exec.py` | ◐ | 缺工作区 jail、任务级预算/超时、注入标记、checkpoint/resume |
| 评测与可观测 | trace；任务成功率/工具准确率/延迟/token；LLM-as-judge 偏差；离线回归 | `AgentResult.usage`、`tests/` | ◐ | 缺 trace 落盘回放、`lank eval`、线上监控 |
| 多智能体与协议 | Sub-Agent/Handoff；MCP（Host/Client/Server、Tools/Resources/Prompts）；Skills 与 MCP 边界；A2A；Harness | 暂无 | ✗ | P1 做 MCP，P2 做 Subagent；本轮先内容沉淀 |
| RAG | 切块、Embedding、向量检索、混合检索、Rerank、引用溯源、评估 | 仅记忆检索可复用组件 | ✗ | P2 做最小 RAG；内容先行 |
| 模型训练类 | RLHF/DPO/GRPO、Agentic RL、VLM 原理 | 不在范围 | — | 只进 `sources.json`/题库，不做代码 |

所有主题的概念讲解与八股题已开始沉淀：

- 概念卡：`content/concepts/`（10 张，覆盖 8 大主题 + RAG 与 API 工程）
- 题库：`content/quiz/`（5 个分组，共 54 题，带答案、要点、源码引用与来源）
- 资料索引：`content/sources.json`

## 3. lankhub 只读调研记录（不改其代码）

**技术栈**（来自 `package.json` / `README.md`）：

- Next.js 16（App Router，Turbopack）+ React 19 + TypeScript 5
- Tailwind CSS 4 + TipTap 3 富文本（含代码高亮、Mermaid）
- SQLite + Prisma 7（`dev.db`、`prisma/schema.prisma`）
- Auth.js v5（`next-auth` 5 beta，Prisma adapter；密码 + 邮箱验证码，JWT session）
- Three.js 0.187（首页/展厅「墨境」）；部署 PM2 + Nginx + Let's Encrypt
- 现有模块：博客文章与合集、评论、动态、音乐（清弦）、简历、后台管理、三维展厅；已有用户/权限体系与 `admin` 后台。

**现有 Prisma 模型**：User、EmailCode、Session、Account、VerificationToken、Collection、Article、Comment、ResumeProfile、ResumeSkill、ResumeExperience、Photo、Poem、Song、Moment、MomentImage 等。

**对后续学习模块的启示（仅记录，尚未实施）**：

1. 学习模块将作为 lankhub 的新路由/页面 + 新 Prisma 模型（如 Concept / QuizQuestion / QuizAttempt / LearningProgress），复用其 Auth.js 用户体系与后台管理。
2. lank 是 Python 项目，接入方式二选一或并用：
   - **本地模式**：lankhub / 本机通过子进程调用 `lank` CLI，读取 `~/.lank/` 下的 JSONL trace 与配置（适合先本地自用、零部署成本）。
   - **服务模式**：FastAPI 包装 `AgentLoop`（SSE 推送 trace 事件 + HTTP 回传确认），Next.js 通过服务端代理调用（上线时需要鉴权限流与代码执行沙箱）。
3. `content/` 下的 JSON/Markdown 可被 Next.js 直接读取（构建期导入或运行时读文件），也可同步进 Prisma/SQLite；字段契约见 `content/README.md`。
4. lankhub 已有 TipTap/Markdown 渲染、代码高亮、后台编辑能力，学习内容后续可直接复用其展示与编辑链路。
5. 正式动手前需与站主确认改动范围、分支与数据结构迁移方案；在那之前本仓库**只做内容数据与 lank 侧接口准备**。

## 4. 建议推进顺序

1. **P0-1 trace 事件流**（`agent/trace.py` + `lank runs`）：网页回放、学习轨迹、成本会话都依赖它。
2. **P0-2 Interaction 抽象**：统一 CLI/TUI/未来 Web 的确认、提问、审批，并让审批事件进入 trace。
3. **P0-3 `lank eval` 评测雏形**：有了 trace 与指标，后续每次优化都能量化验证。
4. **P1**：上下文/记忆解释性事件与面板数据 → 任务预算/超时 → 工作区沙箱与注入标记 → 持久化 resume → MCP 客户端。
5. **P2**：工具容错元数据 → 最小 RAG → Subagent → 结构化输出/模型回退。
6. **内容侧并行**：持续扩充 `content/concepts` 与 `content/quiz`（已扩到 10 卡 / 54 题，新增 RAG、API 工程、工具容错、韧性限流、Subagent/Skill 题），保持与 lank 代码路径绑定；网页开工后即可直接作为学习中心数据源。

每项完成的统一验收标准：有离线测试覆盖、不增加默认 token 开销（或可配置关闭）、产生可回放/可展示的数据（供网页直接使用）。

## 5. 进展记录

### 2026-12-18：P0-1 可观测 trace 已完成

- 新增 `lank/agent/trace.py`：`TraceRecorder` 追加写 `~/.lank/runs/<run_id>.jsonl`（事件固定字段 `run_id / ts / phase / type / data`），ContextVar 让 `AIClient` / `Executor` 自动把事件写入当前 run；`list_runs()` / `load_run()` / `summarize_events()` / `format_event()` 供命令行与网页复用。
- 已埋点事件：`run_start`、`phase_start/end`（含阶段耗时与 token）、`plan_created`、`plan_confirmed`、`plan_abandoned`、`step_start`、`step_end`（含状态/耗时/结果摘要）、`tool_call`（参数预览）、`tool_result`（成功/耗时/结果预览）、`tool_denied`（用户拒绝/无回调拒绝）、`review`（判定/问题数/补步数）、`run_end`（成功/阶段/总耗时/总 token/分阶段 token）。
- 新增 `lank/runs_cli.py`：`lank runs list`（`--limit N`、`--json`）与 `lank runs show <run_id>`（`--json`）；`AgentResult.run_id` 标识任务；`lank run` 结束提示回放命令；配置 `trace_enabled`（默认 true）。
- 测试：新增 4 个用例（完整事件序列与汇总、格式化与非法 run_id、AIClient 工具事件、runs CLI 列表/回放/JSON），总计 62 通过（10 skipped）。
- 仍属 P0 待办：交互抽象（HITL 可插拔）、`lank eval` 任务级评测；记忆/上下文解释性、预算/恢复、沙箱、MCP 等 P1 尚未动。

### 2026-12-18：P0-2 交互抽象（HITL 可插拔）已完成

- 新增 `lank/agent/interaction.py`：
  - `Interaction` 抽象接口：`confirm_plan` / `confirm_tool` / `ask_user` / `confirm_review`
  - `CallbackInteraction`：包装现有 `AgentCallbacks`，TUI / CLI / headless 零改动复用；无确认回调时 `confirm_tool` 返回 False（fail-closed）
  - `AutoInteraction`：全自动批准（脚本/测试/无人工场景，命令黑名单仍生效）
  - `QueuedInteraction(on_request, timeout)`：面向网页（SSE/WebSocket 推送请求 + HTTP 回调 `submit(request_id, answer)`）；请求含 `id / kind / payload`，超时返回安全默认（确认类 False、提问类超时提示）；提供 `pending_count()` 与 `submit()` 返回值，便于并发与错误处理
- `AgentLoop(client, callbacks, interaction=None)`：默认包装 callbacks；计划确认与终审改走 `interaction`；Planner / Executor 把 `confirm_tool` 透传给 `AIClient`；`plan_tools.ask_user` 改走 `loop.interaction.ask_user`
- `AIClient.chat / _run_tool_loop / _execute_tool_calls` 新增 `confirm_tool` 参数：与展示回调 `on_tool_call` 分离；兼容旧调用（无 confirm_tool 时回退 on_tool_call 做确认）；确认回调异常按拒绝处理
- 审计：tools 审批产生 trace `approval` 事件（kind=tool/plan/review，approved，source=interaction/auto/legacy_callback），拒绝仍写 `tool_denied`；`format_event` 支持展示 `approval`
- 测试：新增 `TestInteraction` 5 例（回调包装与安全默认、Loop 自定义交互与审批 trace、工具审批拒绝/允许并核对落盘与 trace、QueuedInteraction 线程往返与超时、ask_user 走 interaction），总计 67 通过（10 skipped）
- 下一步：P0-3 `lank eval` 任务级评测雏形。

### 2026-12-18：P0-3 `lank eval` 任务级评测已完成（P0 全部完成）

- 新增 `lank/eval_runner.py`：
  - 评测集加载/校验（`evals/*.json`，按名称或路径解析；任务 id 唯一、必须有 prompt 与至少一条断言）
  - 断言：`file_exists`（`non_empty`）、`file_contains` / `file_not_contains`（多关键词、`case_sensitive`）、`command`（`expect_exit_code`、`expect_stdout_contains`、超时；`{python}` 替换当前解释器；断言路径限制在工作区内防 `..` 越界）
  - 独立工作区：`config.working_dir_override()` 进程内覆盖 `get_working_dir()` + chdir，任务跑完恢复；默认清理临时目录，`--keep`/`--workdir` 保留产物
  - 评测不写程序性记忆：`AgentLoop(..., record_procedure=False)`；交互走 `AutoInteraction`（命令黑名单仍生效）
  - 报告：通过率/耗时/token（总分与分阶段）/逐条断言明细/run_id；`build_report`、`save_report`（`~/.lank/evals/<suite>.jsonl` 追加）、`load_previous_report`、`compare_reports`（通过率 pp、token/耗时增减、新增通过/失败任务）
- 新增 `lank/eval_cli.py`：`lank eval [suite|路径] [--task ID]... [--model NAME] [--keep] [--workdir DIR] [--json] [--no-save]`、`lank eval --list`；退出码 0 全过 / 1 有失败 / 2 参数配置错误；纯标准库实现便于网页后端复用报告渲染
- 新增默认评测集 `evals/smoke.json`（3 任务：hello_file / calc_result / script_output，覆盖文件、内容、命令断言）
- `cli.py` 帮助与 `eval` 分发、README、todo 同步；测试新增 `TestEval` 4 例 + `working_dir_override` 1 例，总计 72 通过（10 skipped）
- 后续进入 P1：上下文/记忆可解释性、任务预算与超时、断点 resume、工作区沙箱与注入标记、MCP 客户端。

### 2026-12-18：P1-1 上下文与记忆可解释性已完成

- 上下文构成：`ai_client.context_breakdown(messages, tools)` 统计 `system_chars / tools_chars / tools_count / messages_chars / messages_count / by_role / total_chars`；`_create_completion` 每次请求前写 trace `llm_request`（含 model、stream、context）。
- 工具截断可见：`execute_tool` 在 `tool_output_limit` 截断时写 `tool_truncated`（tool、raw_chars、kept_chars、limit）。
- 记忆可解释性：
  - `retriever._score_parts()` 拆分评分：score / relevance / keyword_relevance / semantic / freshness / importance；`search_summaries/search_facts/search_procedures` 结果附带 `explain`
  - 新增 `explain_retrieval(query, top_k)`：返回 enabled、权重、各分区 total/kept/items（含分值与明细）、context（chars/max_chars/truncated/text）；导出到 `lank.memory`
  - 检索/注入在有活动 trace 时写 `memory_retrieve`（query、权重、各分区 top 条目分值）与 `memory_inject`（chars/max_chars/truncated/preview）
  - AgentLoop 在 run_start 后记录调用方传入的记忆注入 `memory_inject`（source=caller，chars/preview）
- 新增 `lank/memory_cli.py`：`lank memory explain <查询> [--top-k N] [--json] [--full]`，纯标准库；`cli.py` 帮助与分发接入；`trace.format_event` 支持 `tool_truncated / llm_request / memory_retrieve / memory_inject`
- 测试：新增内存 explain/事件/CLI 3 例 + `TestContextExplain` 4 例，总计 79 通过（10 skipped）；README/todo/内容卡片与题库同步
- 下一步：P1-2 任务级预算与超时（`run_max_tokens` / `run_timeout_seconds`）。

### 2026-12-18：P1-2 任务级预算与超时已完成

- 新增 `lank/agent/budget.py`：`RunBudget`（客户端累计 token 差值 + 墙钟耗时；`max_tokens`/`timeout_seconds` 为 0 表示不限制）、`BudgetExceeded`、ContextVar 活动预算（`set_active_budget` / `reset_active_budget` / `get_active_budget` / `check_budget_or_raise`）、`reason_text()` 与 `snapshot_data()`。
- 拦截点：
  - `AIClient._create_completion` 发请求前调用 `_check_active_budget()`；chat/complete 识别 `BudgetExceeded` 并返回友好中止消息（不发起请求）
  - `AgentLoop` 在规划后、每轮审核循环开始、ACT 后、REVIEW 后检查；`Executor` 新增 `budget_check`，每步开始前检查，超限则剩余步骤保持 PENDING
- 中止行为：`_abort()` 返回 `success=False`，response 含中止原因（已用/上限）与已完成步骤汇总（`_summarize`）；trace 写 `run_aborted`（reason、used_tokens、max_tokens、elapsed_s、timeout_s、phase、steps_done/steps_total），再写 `run_end(success=False)`；`runs_cli` 列表/详情显示中止原因与原因字段；`trace.format_event` 支持 `run_aborted`
- 配置：`run_max_tokens=200000`、`run_timeout_seconds=1800`（默认开启，0 关闭）；`ai_client` 在未安装 openai 时补齐占位异常类，避免错误处理分支 NameError
- 测试：新增 `TestRunBudget` 4 例（规划后 token 超限中止与事件/汇总、执行器步间停止且保留 1/2 步、超时中止、AIClient 超限不发请求 + RunBudget 置位/复位），总计 83 通过（10 skipped）；README/内容卡片/题库同步
- 下一步：P1-3 断点恢复（持久化 plan/步骤状态 + `lank resume`）。

### 2026-12-18：P1-3 断点恢复已完成

- 新增 `lank/agent/checkpoint.py`：`state_path(run_id)`（与 trace 同目录的 `<run_id>.state.json`）、`save_state`（原子写）、`load_state`、`is_resumable_state`（状态 `running/paused` 且 plan 有步骤）。
- `AgentLoop.run()` 持久化状态：计划确认后、每步结束（Executor `on_step_end`）、审核追加新步骤后、`_finish`（`done/failed/abandoned/rejected`）、`_abort`（`paused` + aborted_reason/aborted_phase）；状态含 plan 快照、steps、review_rounds_used、working_dir、input、parent_run_id。
- 新增 `AgentLoop.resume(run_id)`：校验可恢复 → 新 `run_id` 接续；旧状态克隆为 `status=resumed`、`resumed_by=新id`；新 run 跳过规划/计划确认，重置 IN_PROGRESS→PENDING，写 `run_start(resumed_from)` + `plan_resumed`，从 `review_rounds_used` 继续 review 循环；`_persist` 新状态 `parent_run_id=旧id`。
- trace：`plan_resumed` 进入 `summarize_events`（goal/steps_total）与 `format_event`；`run_start.resumed_from` 汇总为 `resumed_from`；`list_runs` 附加 checkpoint 状态（`run_status / resumable / resumed_by / parent_run_id`）。
- `runs_cli`：list 标 `[可恢复]` / `[已接续->id]` 并提示 `lank resume <最旧可恢复>`；show 显示状态/恢复来源。
- 新增 `lank/resume_cli.py`：`lank resume <run_id> [--cwd DIR]`（默认回原 `working_dir`，`working_dir_override` + chdir；`AutoInteraction`；打印进度与最终回复）；`cli.py` 帮助与分发接入。
- 测试：新增 `TestResume` 3 例（预算中止→恢复只跑剩余步骤/状态与 trace 检查、缺失/已完成/已接续拒绝、resume CLI 端到端与参数校验），总计 86 通过（10 skipped）；README/todo/内容卡与题库（`qm-008`）同步。
- 下一步：P1-4 工作区沙箱与注入标记。

### 2026-12-18：P1-4 工作区沙箱与注入标记已完成

- 工作区沙箱：
  - 新增 `lank/tools/errors.py`：`WorkspaceSandboxError(path, workspace, reason)`，提示如何用 `workspace_allow_outside` / `workspace_sandbox=false` 放行
  - `file_ops._resolve_path()`：先 `realpath` 规范化（展开 `~`、消解 `..` 与符号链接），再判断是否在 `get_working_dir()`（或其例外目录）内；`workspace_sandbox` 默认 true，越界 fail-closed 抛出；6 个文件工具（read/write/replace/search/list/list_code_definition_names）先重抛沙箱异常
  - `tools.execute_tool` 捕获 `WorkspaceSandboxError` → 写 trace `sandbox_denied`（tool/path/workspace/reason）并返回 `(False, "⛔ ...")`；`trace.format_event` 支持展示
  - 配置新增 `workspace_sandbox=True`、`workspace_allow_outside=[]`（例外目录）
  - 边界如实记录：`execute_command` 的 shell 命令本身不做路径 jail，仍由危险命令黑名单 + 确认门/审批控制，生产上线需 OS/容器级隔离
- 外部内容不可信标记（间接提示词注入防护）：
  - 新增 `lank/agent/untrusted.py`：`UNTRUSTED_TAG="untrusted_tool_output"`、`prepare_tool_message()`（按配置 `untrusted_output_markers` 与工具元数据 `untrusted_output` 决定是否包裹）、`sanitize_untrusted_text()`（转义内容里自带的同名标签，防伪造闭合标签逃逸）、`get_untrusted_notice()`（系统提示词安全说明）
  - 工具注册表 `register_tool` 新增 `untrusted_output` 元数据（默认 True；`submit_plan/get_plan/step_done/ask_user/submit_review`、待办工具、记忆写入/遗忘、系统信息/时间/计算设为 False；读文件、搜索、命令输出、记忆检索保持 True；未知工具按不可信处理）
  - `AIClient._execute_tool_calls` 只把喂回模型的 tool 消息替换为带标记文本（展示回调、终结文本、trace 预览仍为原始结果），`tool_result` 事件记录 `untrusted_marked`；`_build_system_prompt` 与 `get_plan_prompt/get_exec_prompt/get_review_prompt` 追加安全说明
  - 配置新增 `untrusted_output_markers=True`（关闭后不包裹、不追加说明）
- 测试：新增 `TestSandboxAndUntrusted` 6 例（文件工具越界拒绝 + `sandbox_denied` trace/format、例外目录与关闭开关、符号链接逃逸（环境不允许时 skip）、不可信元数据/包裹/转义/开关、AIClient 包裹但展示回调保持原始、三段提示词含安全声明），总计 92 通过（11 skipped：环境缺依赖 + Windows 无符号链接权限）；修正 2 个旧测试将工作区切到各自临时目录
- 文档/内容同步：README（功能/配置表/结构树/测试数）、todo.md、本文件、`content/concepts/reliability-security.md`、`context-engineering.md`、`tool-calling.md`、`evaluation-observability.md`（测试数）与题库对应条目
- 下一步：P1-5 MCP 客户端；之后按 roadmap 进入内容扩充与网页阶段。

### 2026-12-18：P1-5 MCP 客户端已完成

- 新增 `lank/mcp_client.py`（纯标准库最小 MCP 客户端）：
  - `MCPSession`：stdio 拉起服务器子进程，按行分隔 JSON-RPC 2.0；读取线程 + 队列 + 请求锁；`initialize`（protocolVersion/clientInfo）→ `notifications/initialized` → `tools/list`（跟随 `nextCursor` 分页）→ `tools/call`；每个请求带超时（`mcp_connect_timeout=20` / `mcp_call_timeout=60`），服务器噪声行跳过、服务器请求回 Method Not Found、关闭时 terminate/kill + 回收读取线程
  - 结果解析：`content` 的 text/image/audio/resource 块与 `structuredContent`；`isError=true` 抛 `MCPToolError`
  - 注册接入：`load_and_register(servers=None, force=False)` 读取 `mcp_servers`（字典或列表），把 `tools/list` 工具注册为 `mcp__<server>__<tool>`（非法字符替换、超 64 字符截断加哈希；JSON Schema → lank `parameters`，枚举写入描述）；`category="mcp"`、`approval="confirm"`、`untrusted_output=True`、`danger_level=1`、`metadata={"mcp_server","mcp_tool"}`；仅 ACT 阶段下发（`toolset.exec_phase_tools` 动态纳入，PLAN/REVIEW 不变）
  - 失败隔离：单服务器启动/握手/列表失败仅记报告与 warning，不影响其他服务器与主流程；`mcp_enabled=false` 全局跳过；`reset_mcp()` 关闭会话并注销 MCP 工具；`ensure_mcp_loaded()` 供入口安全调用
  - `tools/__init__.py`：`register_tool` 新增 `metadata` 字段与 `unregister_tool(name)`（缓存失效）
- 新增 `lank/mcp_cli.py`：`lank mcp list [--json]`（服务器状态/协议版本/发现的工具）、`lank mcp tools [server] [--json]`（注册名/原始名/描述/参数/确认与不可信说明）；命令结束自动 `reset_mcp()` 关闭子进程
- 接入与配置：`cli.py` 帮助/分发加 `mcp`，并在 `tui/ai/run/resume/eval` 启动时调用 `ensure_mcp_loaded()`；配置新增 `mcp_enabled=True`、`mcp_servers={}`、`mcp_connect_timeout=20`、`mcp_call_timeout=60`
- 测试：新增 `tests/fake_mcp_server.py`（分页 tools/list + echo/add/fail）与 `TestMCP` 5 例（握手/分页/调用/错误/超时、加载注册+工具集/参数校验/不可信标记、四类配置失败隔离与关闭开关、名称清洗与 schema 映射、CLI list/tools/json 与清理），总计 97 通过（11 skipped）
- 文档/内容同步：README（功能节/配置表/结构树/97 测试/边界：未实现 Streamable HTTP、Resources/Prompts、热更新）、todo.md（P1 全部完成）、本文件、`content/concepts/multi-agent-protocols.md`、`tool-calling.md`、`reliability-security.md`、`evaluation-observability.md` 与题库 `qe-007`/`qe-010`/`qm-010`
- 下一步：内容侧求职向扩充（RAG、API 工程、框架对比、简历表达、模拟面试）与网页阶段（先本地，后续在 lankhub 上加学习模块）。

### 2026-12-18：P2-1 最小 RAG 知识库已完成

- 新增 `lank/kb.py`（纯标准库最小 RAG）：
  - 切块 `chunk_text()`：段落优先合并 + 超长段落滑窗 + 相邻块重叠（块长≤`kb_chunk_size` 默认 800、重叠 `kb_chunk_overlap` 默认 120）
  - 入库 `ingest_text/ingest_file/ingest_path`：持久化 `~/.lank/kb/index.json`（`docs` + `chunks`，`atomic_write_json` + 线程锁）；同 `doc_id` 覆盖更新；目录递归过滤文本后缀、跳过隐藏/依赖目录与二进制、单文件 `kb_max_file_bytes` 上限
  - 检索 `search_kb()`：关键词覆盖率（英文词 + 中文 2-gram）+ 短语命中 +0.15；`kb_vector_enabled=true` 且本地 fastembed 可用时 `0.7*keyword + 0.3*semantic`；返回 `score/explain（keyword_relevance/phrase_match/semantic）/doc_id/title/source/chunk_index/text`；`format_search_results()` 输出 `[编号]《标题》(doc/source/chunk/score)` 引用文本；`list_docs/delete_doc/clear_kb`
  - trace：入库写 `kb_ingest`、检索写 `kb_retrieve`（含 hits/top/citations）；`trace.format_event` 已支持
- 新增 `lank/tools/kb_tools.py`：`kb_ingest`（文件/目录走 `file_ops._resolve_path` 工作区沙箱，越界→`sandbox_denied`；`approval="confirm"`；支持 text 直接入库）、`kb_search`（`untrusted_output=True`，防间接注入）、`kb_list`；仅 ACT 阶段可用（`exec_phase_tools` 动态纳入）
- 新增 `lank/kb_cli.py`：`lank kb ingest/search/list/delete/clear --yes`（支持 `--json`/`--top-k`/`--title`/`--id`/`--no-recursive`）；`cli.py` 帮助与分发接入
- 配置新增：`kb_top_k=5`、`kb_chunk_size=800`、`kb_chunk_overlap=120`、`kb_max_file_bytes=2097152`、`kb_vector_enabled=False`
- 测试：新增 `TestRAG` 4 例（切块、入库/检索/引用/持久化/trace、工具+沙箱+工具集、CLI），总计 106 通过（11 skipped）
- 学习内容：新增 `content/concepts/rag.md` 与 `content/quiz/05-rag-api.json` 的 RAG 4 题（`qr-*`）；`content/README.md` 同步结构

### 2026-12-18：P2-2 API 工程（模型层）已完成

- `lank/ai_client.py`：
  - 新增 `extract_usage()`（对象/dict 统一解析 prompt/completion/total 与缓存命中：OpenAI `prompt_tokens_details.cached_tokens` / DeepSeek `prompt_cache_hit_tokens`）；`_accumulate_stream` 复用；`_record_usage_dict` 累计 `total_cached_tokens` 并在有命中时传 `cached_tokens=` 落盘；`usage_summary()` 显示缓存命中与占输入比例；`reset_usage()` 归零
  - `_create_completion` 支持 `response_format` 与 `fallback_models` 降级路由：按模型链逐级尝试，429/5xx/连接/超时/模型或上下文相关 400 可降级；写 trace `model_fallback`（from/to/reason）并 `set_model()` 粘性切换；401 不重试不降级；流式 `stream_options` 400 仍自动去参重试
  - 新增 `structured_complete(messages, schema, ...) -> (success, data, error)`：按 `structured_output_mode` 起点走 `json_schema → json_object → none` 降级链（400 自动降级并写 `structured_output_degraded`），`strict` 可配；`parse_json_content()` 去除 ```json 围栏；`validate_json_schema()` 最小校验（type/required/properties/items/enum）；`complete()` 支持透传 `response_format`
- `lank/utils.py`：`record_token_usage(..., cached_tokens=0)` 写入 `stats.json` 的 `total_cached_tokens` 与按天 `cached_tokens`；`get_stats_summary()` 显示缓存命中与占比
- trace：`format_event` 支持 `model_fallback` / `structured_output_degraded` / `kb_retrieve` / `kb_ingest`
- 配置新增：`fallback_models=[]`、`structured_output_mode="json_schema"`、`structured_output_strict=True`
- 测试：新增 `TestAPIEngineering` 5 例（缓存字段解析、缓存统计/摘要/流式、结构化成功+校验+解析失败、400 自动降级+trace、备用模型路由+粘性+trace），总计 106 通过（11 skipped）
- 学习内容：新增 `content/concepts/api-engineering.md` 与 `content/quiz/05-rag-api.json` 的 API 4 题（`qapi-*`）；`content/README.md` 同步为 10 卡 / 5 组 / 48 题
- 文档同步：README（功能节/配置表/结构树/26 内置工具/106 测试）、todo.md（P2-1/P2-2 完成，P2 剩余工具容错元数据/Subagent/RAG 评测）、本文件
- 下一步：P2 其余（工具级容错元数据与结构化错误、Subagent/Skill 流程、RAG 评测指标）或转内容侧（框架对比/简历表达/模拟面试）与网页阶段。

### 2026-12-18：P2-3 工具级容错元数据与结构化错误已完成

- `lank/tools/errors.py` 扩展：`ToolErrorInfo(code, message, hint, retryable)`（`format()` 输出 `错误[code]: ...` + `提示: ...`）、`ToolError(message, code, hint, retryable)`（工具主动抛出的业务级结构化错误）、`ToolTimeoutError(timeout, name)`；保留 `WorkspaceSandboxError`
- `lank/tools/__init__.py`：
  - `register_tool` 新增 `timeout / retryable / readonly / idempotent` 元数据（只读默认幂等；timeout 为 None/0 不限时）；工具注册表保存并随 `get_tool` 读取
  - 新增 `ToolExecutionResult{ok, output, error, tool, attempts, duration_ms}` 与 `execute_tool_result(name, arguments)`；原创 `execute_tool()` 保持 `(bool, str)` 兼容包装
  - 错误分类与提示：`unknown_tool / invalid_arguments / sandbox_denied / timeout / execution_error`；沙箱拒绝仍写 trace `sandbox_denied`，`ToolError` 保留自定义 code/hint/retryable
  - 超时执行：`_run_with_timeout()` 用守护线程 join 等待上限（Python 线程不可强杀，外部调用仍应有协议级超时）；超时信息 retryable=True
  - 安全重试：仅当 `retryable=True` 且（`readonly` 或 `idempotent`）且错误 retryable 时，按 `tool_max_retries`（默认 1，0=不重试）重试；非幂等写工具强制不自动重试；重试写 trace `tool_retry`；`tool_result` 事件由 ai_client 增加 `error_code / attempts`，`format_event` 显示 `fail[code]`
  - 内置元数据标注：只读工具（file_ops 读取/搜索/列目录/代码定义、system 三工具、todo_list、memory_search/recall、get_plan、kb_search/kb_list）`readonly=True`；`write_to_file`/`kb_ingest` `idempotent=True`；`execute_command`/`replace_in_file` 等保持非只读非幂等
  - 工具失败的错误结果不再包裹不可信外部内容标记（运行层生成），成功的外部工具结果仍包裹
- `lank/mcp_client.py`：MCP 工具 `annotations`（`readOnlyHint / idempotentHint / destructiveHint`）映射为 `readonly / idempotent / retryable / danger_level`；MCP 错误改用 `ToolError` 分类（`mcp_tool_error`/`mcp_error`/`timeout`）；`lank mcp tools` 输出括号标注只读/幂等/可重试/破坏性
- 配置新增：`tool_max_retries=1`
- 测试：新增 `TestToolFaultTolerance` 6 例（内置元数据、结构化错误码+沙箱、timeout 元数据、安全重试+trace、`ToolError` 与自定义重试、ai_client trace error_code/attempts），更新 MCP 测试断言 annotations 映射；总计 112 通过（11 skipped）
- 学习内容：更新 `tool-calling.md`、`reliability-security.md`、题库 `qt-005`、`qm-009`、`qm-010`，新增 `qt-011`（元数据与安全重试）与 `qt-012`（结构化错误与审计），题库 48→50 题
- 文档同步：README（功能节/配置表/结构树/112 测试/边界）、todo.md（P2-3 完成，P2 剩余 Subagent/Skill、RAG 评测、通用幂等键/熔断限流）、本文件、`content/README.md`
- 下一步：P2 剩余 Subagent/Skill 式流程与 RAG 自动评测指标；之后内容求职向扩充与网页阶段。

### 2026-12-18：P2-4 Subagent 与 Skill 式流程已完成

- Subagent（`lank/tools/subagent_tools.py`）：
  - `subagent(task)`：通过 `agent.context.get_current_loop()` 取父 `AIClient` 与 `Interaction.confirm_tool`，只把 `task` 作为子智能体唯一用户消息（不共享父对话历史），以 `stream=False`、独立系统提示词 `SUBAGENT_PROMPT` 运行；只回传「摘要 + 工具数/tokens 增量/耗时」；摘要受 `subagent_result_max_chars`（默认 2000）截断
  - 工具集：`exec_phase_tools()` 排除 `subagent / submit_plan / get_plan / step_done / submit_review / ask_user`（防递归/防等用户/防自审）；`ContextVar` 深度护栏 `subagent_max_depth`（默认 1）；`subagent_enabled=false` 可关
  - 错误：`ToolError` 结构化 `subagent_disabled / invalid_arguments / subagent_depth_exceeded / subagent_unavailable / subagent_failed`
  - trace：`subagent_start` / `subagent_end`（task 预览、depth、tokens_used、耗时、摘要预览/截断、tools_available）；嵌套内部 AIClient 事件仍落同一 run
  - 工具注册：`category="agent"`、`approval="none"`、`danger_level=1`、`untrusted_output=True`（摘要基于外部内容按不可信标记回传）
- Skill 式流程：
  - 新增 `lank/skills.py`：`SKILLS_DIR=~/.lank/skills`，读取 `<name>/SKILL.md`（兼容 `skill.md/SKILL.markdown`）；简单 frontmatter 解析 `description/tags/name`（不依赖 PyYAML）；`list_skills(include_body=False)` 只返回元数据；`get_skill` 校验名称正则与 realpath 边界（防路径穿越/符号链接逃逸）；`format_skill`；`get_skill_index_text()` 生成受 `skill_index_max_chars` 限制的索引（无技能/禁用返回空）
  - 提示词接入：`get_plan_prompt / get_exec_prompt / get_subagent_prompt` 与 `AIClient._build_system_prompt` 追加技能索引（不含正文）；新增 `SUBAGENT_PROMPT` 与 `get_subagent_prompt()`（支持 `subagent_prompt` 覆盖）
  - 新增 `lank/tools/skill_tools.py`：`load_skill(name)`（按需读取正文，受 `skill_max_chars` 限制，写 trace `skill_load`；不存在/禁用抛 `skill_not_found/skill_disabled` 结构化 ToolError）、`list_skills()`；两者只读、`untrusted_output=False`、`approval="none"`、仅 ACT 阶段可用
  - 新增 `lank/skill_cli.py`：`lank skill list [--json]`、`lank skill show <name> [--json]`；`cli.py` 帮助与分发接入
- 配置新增：`subagent_enabled=True`、`subagent_max_depth=1`、`subagent_result_max_chars=2000`、`subagent_prompt=""`、`skills_enabled=True`、`skill_index_max_chars=1500`、`skill_max_chars=6000`
- trace：summary/format 支持 `subagent_start/subagent_end/skill_load`
- 工具数 26→29（+subagent、load_skill、list_skills）；测试新增 `TestSubagentAndSkills` 5 例（技能解析/索引/加载、工具/提示词/截断/trace、skill CLI、subagent 上下文隔离与 trace、subagent 守卫/错误/截断）+ 工具数断言更新，总计 117 通过（11 skipped）
- 学习内容：更新 `multi-agent-protocols.md`、`memory.md`、`evaluation-observability.md`，题库新增 `qe-011`（Subagent）与 `qe-012`（Skill 渐进披露与边界），共 10 卡 / 5 组 / 52 题校验通过
- 文档同步：README（功能节/配置表/结构树/29 内置工具/117 测试）、todo.md（P2-4 完成，剩余 RAG 评测/通用幂等键与熔断/Skill 引用文件按需加载）、本文件、`content/README.md`
- 下一步：P2 剩余（RAG 自动评测指标、通用幂等键/熔断限流、Skill references 二级加载）或内容求职向扩充（框架对比、简历表达、模拟面试）与网页阶段。

### 2026-12-18：P2-5 RAG 自动评测 / API 韧性 / 幂等缓存 / Skill 引用（P2 全部完成）

- RAG 自动评测（`lank/kb_eval.py` + `kb_cli.py`）：
  - 评测集格式：`{name, top_k, thresholds, cases:[{id,question,expected_doc_ids,expected_keywords,answerable}]}`；校验非法输入
  - 指标：Hit@k、Recall@k、MRR、NDCG@k（文档级去重排序 + 对数折损）、片段关键词覆盖率（expected_keywords 在命中片段中的覆盖）、拒答准确率（answerable=false 时要求检索为空）；支持 `thresholds` 阈值与 `failed_thresholds`、失败归因（expected_doc_not_retrieved / unanswerable_false_positive）
  - CLI：`lank kb eval <dataset.json> [--top-k N] [--json]`（通过 0 / 阈值未过 1 / 输入错误 2）；`format_kb_eval_text` 终端报告
  - 测试：`TestRAGEval` 3 例（指标与阈值、失败归因与 top_k、CLI + 异常），总计 125 通过（11 skipped）
- API 韧性（`lank/resilience.py` + `ai_client.py`）：
  - `CircuitBreaker` 三态（closed/open/half_open，冷却后单探测，线程安全，可注入 clock，threshold<=0 禁用）；`RateLimiter` 滑动窗口（超限抛 `RateLimitExceeded(retry_after)`，不阻塞）；`QuotaExceeded(used, quota)`
  - AIClient：按模型 `_breaker_for()`（`circuit_breaker_threshold=5`、`circuit_breaker_cooldown=60`）；`api_rate_limit_rpm`（每次实际请求 `_issue` 前 acquire，含降级/重试）；`api_daily_token_quota` + `utils.get_today_tokens()` 读 stats.json 当日 tokens；拦截写 trace `api_blocked`（reason=circuit_open/rate_limit/quota），熔断可按 fallback_models 降级；`_format_error` 输出可读中文；401/400 不计熔断失败
- 幂等结果缓存（`tools/__init__.py`）：
  - `idempotent=True` 且非只读工具成功结果按 `sha256(工具名+工作目录+规范化参数)` 缓存（`tool_idempotency_enabled`、`tool_idempotency_ttl=300`、`tool_idempotency_cache_max=256`，LRU 驱逐 + TTL 过期）；命中 `ToolExecutionResult.cached=True`、写 trace `tool_idempotent_hit`，不重复执行副作用；只读工具不缓存；`clear_tool_idempotency_cache()`/`tool_idempotency_cache_size()`；`tool_result` trace 增加 `cached`
- Skill 引用文件二级按需加载（`skills.py` + `skill_tools.py` + `skill_cli.py`）：
  - `get_skill` 返回 `references`（技能目录下非清单文件，相对路径、跳过隐藏/符号链接越界，最多 50）；`format_skill` 列出引用清单；`get_skill_reference(name, reference)` 解析并校验路径（禁绝对路径/盘符/`..`/清单文件/符号链接逃逸）、跳过二进制与超大文件、大小上限；
  - `load_skill(name, reference="...")` 读取引用并写 trace `skill_load`（含 reference）；缺失技能 → `skill_not_found`，缺失引用 → `skill_reference_not_found`（hint 列可用引用）；`skill_max_chars` 截断；
  - `lank skill show <name> --reference <path> [--json]`；`list/show --json` 输出 `references`
- 配置新增：`api_rate_limit_rpm=0`、`api_daily_token_quota=0`、`circuit_breaker_threshold=5`、`circuit_breaker_cooldown=60`、`tool_idempotency_enabled=True`、`tool_idempotency_ttl=300`、`tool_idempotency_cache_max=256`
- trace：format_event 支持 `api_blocked`、`tool_idempotent_hit`；`skill_load` 显示 reference
- 测试：新增 `TestRAGEval` 3 例、TestResilienceAndIdempotency 4 例、技能引用 1 例，总计 125 通过（11 skipped）
- 学习内容：更新 `rag.md`、`api-engineering.md`、`tool-calling.md`、`reliability-security.md`、`evaluation-observability.md`、`multi-agent-protocols.md`；题库更新 `qr-004`、`qapi-003`、`qm-009`、`qe-012`，新增 `qapi-005`（熔断/限流/配额）、`qapi-006`（幂等键/结果缓存），共 52→54 题
- 文档同步：README（功能节/配置表/结构树/125 测试/边界）、todo.md（P2 全部完成，下一步内容+网页）、本文件、`content/README.md`
- 下一步：内容侧求职向扩充（框架对比、项目简历表达、模拟面试）与网页阶段（lankhub 学习模块）。


### 2026-12-18：求职向内容与交互式学习网页已完成（网页先在 lank 仓库内，待用户审核后自行合并 lankhub）

- 求职向内容：
  - 新增概念卡 `content/concepts/frameworks.md`（手写 ReAct 循环 vs LangChain/LangGraph（StateGraph/Checkpointer/interrupt/recursion_limit）vs CrewAI / AutoGen / OpenAI Agents SDK / LangGraph 多 Agent / 低代码平台；框架无关工程要素清单；面试答法与追问）
  - 新增题库分组 `content/quiz/06-career-interview.json`（`qfw-001~005`，concept=frameworks）
  - 新增求职指南 `content/career/interview-guide.md`：简历一句话 / 技术栈关键词 / 量化要点、60 秒项目介绍模板、12 个高频追问（结合 lank 代码答题要点）、三轮模拟面试流程与反问、投递前自检清单、继续补强方向
  - 内容统计：11 张概念卡 / 1 份求职指南 / 6 组 59 题；`content/README.md` 同步
- 交互式学习网页（`lank web`）：
  - 后端 `lank/web_server.py`（纯标准库 `ThreadingHTTPServer` + JSON API）：
    - 内容类：`/api/overview`（统计/学习阶段/快捷命令）、`/api/concepts`、`/api/concepts/<slug>`（Markdown + 解析出的主题/难度/关联代码/摘要）、`/api/quiz`、`/api/sources`、`/api/career`
    - 源码对照：`/api/code?path=&start=&end=`（仅仓库内相对路径、文本扩展名白名单、≤512KB、真实路径边界校验、返回行范围与总行数）
    - 轨迹：`/api/runs?limit=`（复用 `trace.list_runs`，含 checkpoint 状态）、`/api/runs/<id>`（事件流 + 去重后的详情行 + summary + state + finished）；`POST /api/runs/start`（后台线程运行 `AgentLoop(..., AutoInteraction(), record_procedure=False)`，`AgentLoop.run(..., run_id=...)` 支持预生成 id 供轮询；单任务互斥（409）；任务在 `~/.lank/web_workspaces/<run_id>/` 独立目录通过 `working_dir_override` 运行；`is_ready` 失败时快速收尾并在轨迹/job 状态说明原因）
    - 记忆解释：`/api/memory/explain?q=&top_k=`（复用 `explain_retrieval` + `format_explain_text`）
    - 评测报告：`/api/eval/reports`（读取 `evals/*.json` 概览与 `~/.lank/evals/*.jsonl` 最近报告、历史次数与 `compare_reports` 对比）
    - 安全：默认仅监听 `127.0.0.1`；静态资源与 API 均做路径边界校验；POST 体积上限；错误统一 JSON
  - 前端 `web/`（无构建、无 CDN）：`index.html`（侧边栏七页导航）、`styles.css`（深色终端风格 + 响应式）、`app.js`（hash 路由、轻量安全 Markdown 渲染、概念卡源码弹窗、八股自测进度 localStorage、轨迹时间轴过滤/展开/轮询、记忆解释面板、评测报告、求职指南目录）
  - CLI：`lank web [--host] [--port] [--no-open]`；`lank/__main__.py` 优先拦截 `web`（缺 rich/prompt_toolkit 也能启动）；`cli.py` 帮助/分发接入
  - 测试：新增 `TestWeb` 6 例（静态与内容 API、源码片段边界与越界拒绝、轨迹列表/详情/非法 id、发起任务失败路径与 409 互斥/隔离工作目录、记忆解释 API、评测报告与对比）；总计 **131 tests OK（11 skipped）**
  - 文档：README（特性/命令/结构树/测试数）、todo.md（内容与网页完成，下一步用户审核并自行合并 lankhub）、本文件；`content/README.md` 同步
- 边界与说明：
  - 网页发起的任务因缺少 `openai`/API Key 时不会调用真实模型，只产生失败轨迹（已验证）；真实任务与 `lank eval` 报告需在配置 API Key 后体验
  - 网页任务为单机单任务、自动确认；未做多用户/鉴权/远程部署，后续合并进 lankhub 时再补用户体系与任务隔离
  - `D://aboutWork//assignment//lankhub` 全程只读参考，未做任何修改


### 2026-12-18：网页视觉风格对齐 lankhub（纸墨/水墨）

- 只读参考 lankhub（`D://aboutWork//assignment//lankhub`，未改动任何文件）：`src/app/globals.css`（纸白/墨色变量、宋体栈、代码块与 copy-btn 样式）、`layout.tsx`、`Navbar.tsx`、`Footer.tsx`、`ArticleCard.tsx`、`BlogHeader.tsx`、`BlogTabs.tsx`、`Toast.tsx`、`BlogSearch.tsx`、`CodeBlock.tsx`、`Article` 详情页。
- 对齐内容：
  - 配色：纯白纸底 `#ffffff`、次级 `#f6f6f6`、墨色文字 `#1a1510`、次要 `#5c554d`、柔 `#7d766d`、弱 `#a3a3a3`、描边 `#e8e8e8/#d9d9d9`、印章朱红 `#9e2b25`；状态色改为低饱和水墨色系（橄榄绿/赭石/朱红/黛蓝）
  - 字体：中文宋体栈（Noto Serif SC → 思源宋体 → Songti/SimSun 兜底），代码用 Geist Mono / JetBrains Mono 优先
  - 结构：由侧边栏改为 lankhub 同款 sticky 顶栏（品牌 + 文本导航 + 墨色下划线 + GitHub/版本）+ 页脚；内容居中列、居中页头
  - 组件：细灰描边小圆角卡片（hover 边框加深 + 阴影）、墨黑主按钮、rounded-full 灰底标签、圆角胶囊搜索框、深墨代码块与源码弹窗（头部 `#2a241e`、主色 `#1a1510`、暖白字）、深色 Toast、首屏朱红印章「学」；表格/状态标签等保持可读性
  - 视图保持不变（总览/概念卡/八股自测/任务轨迹/记忆解释/评测报告/求职指南），仅重写 `web/styles.css`、调整 `web/index.html` 与 `app.js`（顶栏/页脚挂载点、`data-view` 宽度、入场动画、摘要去 Markdown 记号）
- 技术栈说明：lankhub 为 Next.js 16 + React 19 + TS + Tailwind 4 + lucide-react + Prisma；为保证 `lank web` 零构建离线可运行，本仓库前端仍用原生 HTML/CSS/JS + 标准库服务；新增 `web/README.md` 给出设计变量与合并映射（路由/组件/CSS 变量/Tailwind 类/数据层/任务隔离），便于你审核后自行迁移到 lankhub。
- 验证：重跑全部离线测试 131 通过（11 skipped）；无头浏览器截图核对总览/概念卡/概念详情/八股自测/任务轨迹详情/记忆解释/求职指南及 600px 窄屏布局。


### 2026-12-18：按反馈重做网站内容为「闯关式一条龙学习路线」（风格/配色保留）

- 反馈：风格与配色 OK，但之前只是资料陈列，不是设想的「先整理收集的资料与八股 → 做成一条龙学习路线 → 像游戏一样过关斩将 → 含写代码环节与框架结构可视化」。
- 课程数据层 `content/course/`：
  - `curriculum.json`：6 章 14 关（第一章 Agent 骨架 3 关 / 第二章 工具与上下文 2 关 / 第三章 记忆与 RAG 2 关 / 第四章 可靠安全与 API 工程 3 关 / 第五章 评测协议与框架 3 关 / 终章 Boss 1 关），含 XP（共 1160）、时长、目标、可视化类型、概念卡映射、八股题号、代码练习、源码引用、参考资料与面试提示；5 个段位（初入墨境→独当一面）
  - `lessons/` 14 份讲义：整理成「为什么学 → 核心知识 → 源码对照 → 一句话记住」的连续课程，含表格/代码块
  - `exercises.json`：9 个 Python 代码实战（ex-react-loop / ex-validate-args / ex-trim-history / ex-score-memory / ex-chunk-text / ex-prepare-resume / ex-safe-path / ex-summarize-trace / ex-boss-runtime），含 prompt、starter_code、隐藏 tests、hints、solution（共 41 条断言测试）
  - 59 道题全部编入各关；Boss 复用 5 道跨章高频题；测验进度与题库互通
- 后端 `lank/course.py` + `web_server.py`：
  - `load_curriculum()` 校验引用（题号/练习/概念卡/讲义/图类型/顺序）；`get_level_detail()` 解析八股题（含 groupTitle/conceptTitle）、公开练习信息（不含 tests/solution）、参考来源与上一关/下一关
  - `run_exercise()`：临时目录写 solution.py + 测试驱动，`python -E -s -B` 子进程运行（默认 6s 超时、Windows 无窗口），逐条执行隐藏测试捕获 `BaseException` 并输出 JSON；返回结构化通过/失败明细、stdout/stderr、耗时；黑名单拦截文件/网络/进程/动态执行/退出类调用；参考实现单独查看
  - 新 API：`GET /api/course`、`GET /api/course/levels/<id>`、`GET /api/exercises/<id>/solution`、`POST /api/code/run`
- 前端（零构建，纸墨风格保留）：`web/diagrams.js` 14 个可视化 builder + 通用步骤高亮/自动播放（SVG 流程图与 HTML 条形/对照表）；`app.js` 首页换成闯关地图（进度条、段位、继续闯关、预览全部关卡、重置、章节进度、节点状态/标签/XP，锁定关提示先过上一关）；关卡页（目标+讲义、结构图、八股试炼、代码编辑器【Tab 缩进、Ctrl+Enter 运行、草稿暂存、隐藏测试名称、提示折叠、参考实现】、测试结果列表、面试提示/概念卡/源码/资料延伸、右侧通关条件卡片与「完成本关」解锁、通关横幅）；Markdown 渲染补表格；learn 页 1200px 加宽与图字号放大
- 测试：新增 `TestCourse` 3 例 + `TestWeb` 课程与代码运行 HTTP 端点 1 例；总计 **135 tests OK（11 skipped）**
- 端到端浏览器验证（CDP）：预览模式进入第 2 关 → 标记全部八股 + 运行参考解 4/4 通过 → 完成本关 +80 XP → 解锁下一关 → 地图进度 1/14；14 个可视化图批量渲染检查；第 6 关表格渲染；概念卡/题库等原页面测试无回归
- 文档同步：`content/README.md` 增加 `course/` 契约与玩法；`web/README.md` 增加 `diagrams.js`、闯关路由/组件、代码练习接口与合并映射；README/todo/learning-roadmap 更新；`lankhub` 仍未改动

### 2026-12-19：按反馈重做为「从零搭建 mini-lank」项目搭建路线（去掉 XP/段位/闯关）

- 反馈：网页风格配色没问题，但内容不对——不是刷题闯关，而是**先引导搭好一个和 lank 同构的框架，再照着框架一块块填代码，直到完整项目做完**；XP、段位、关卡这些游戏化元素不要（「像玩游戏」只是比喻）。
- 课程内容重写：
  - `content/course/project/`：新增 mini-lank 项目骨架（7 个骨架文件：`run.py`、`README.md`、`minilank/__init__.py`、`minilank/llm.py` MockLLM、`minilank/prompts.py`、`minilank/tools/errors.py`、`minilank/agent/__init__.py`）
  - `curriculum.json`：改为 `project`（项目蓝图树）+ 5 阶段 15 步：① 立骨架（config、types）② 上下文与工具（context、tools 注册表、builtin+沙箱）③ 记忆与知识（memory、kb）④ 可靠性与可观测（trace、budget、checkpoint、resilience）⑤ 装上大脑交付项目（agent loop、cli 装配、eval、收尾）；删除 XP/段位/关卡，新增 `file`、`file_action`、`outputs`、`read_files`、`extra_diagrams`；59 道八股改为步骤内的「面试怎么问」参考题（15 步恰好覆盖且不重复）
  - `lessons/`：15 份「施工讲义」（这一步做什么 / 在框架里的位置 / 核心知识 / 接口规则 / 实现思路 / 常见坑 / 面试怎么问 / 对照 lank 源码 / 一句话记住），旧 14 份闯关讲义移除
  - `exercises.json`：14 个模块练习（`ex-config`、`ex-normalize-decision`、`ex-context`、`ex-tool-registry`、`ex-builtin-tools`、`ex-score-memory`、`ex-rag-retrieve`、`ex-trace`、`ex-budget`、`ex-prepare-resume`、`ex-resilience`、`ex-agent-loop`、`ex-assemble`、`ex-eval`），每个含 `target_file` + 完整 starter / 参考实现 + 80 条隐藏断言；旧 9 个练习重构进对应模块
- 后端：
  - `lank/course.py` 重写：`load_project_scaffold()`、`load_curriculum()` 校验引用与目标文件一致性、`load_course_summary()`（项目蓝图 + 阶段 + 步骤 + 统计）、`get_step_detail()`（施工讲义/八股/练习公开信息/`read_files` 骨架文件内容）、`get_scaffold_file()`；`build_project_tree(files, target_id, code)` 组装「骨架 + 各模块参考实现 + 用户已完成步骤的草稿 + 本次代码」；`run_exercise(id, code, files)` 在临时项目里以 `python -E -s -B` 子进程 `importlib.import_module(目标模块)` 逐条执行断言（10s 超时，黑名单改为允许文件读写、拦截外部进程/网络/动态执行/危险系统调用）；`export_project(files)` 生成可运行 `mini-lank.zip` + `PROGRESS.md`
  - `web_server.py`：`/api/course/steps/<id>`（兼容旧 `/api/course/levels/<id>`）、`/api/course/scaffold?path=`、`POST /api/code/run` 支持 `files`、`POST /api/project/export`（二进制 zip，带 `Content-Disposition`），请求体上限调到 768KB
- 前端（纸墨风格保留）：
  - 首页 `#/learn` 改为「从零搭建 mini-lank」：项目进度（已完成 x/15 步，无 XP/段位）、继续搭建 CTA、下载项目 zip、预览全部步骤/重置；**项目蓝图卡片**（按目录分组展示 21 个项目文件：骨架文件可点击看源码，模块文件显示「第 N 步」与 你已写/下一步要写/待写 状态并可跳转步骤）；5 个阶段 15 步列表（文件路径标签、状态、当前步骤高亮）
  - 步骤页 `#/learn/<stepId>`：施工说明（本步产出 + 可折叠骨架文件 + 讲义）、它在项目里的位置（结构图，收尾步 2 个图）、动手补全代码（目标文件名、隐藏测试名、提示、编辑器/Tab/Ctrl+Enter/草稿、运行测试、参考实现）、面试怎么问（折叠的八股题同步题库进度、面试答法、概念卡/源码/资料）；右侧目标卡片（目标文件、隐藏测试状态、完成这一步解锁、下一步）
  - 运行测试时自动带上「已完成步骤」的代码草稿（`files`），后续步骤跑在用户自己的前置模块上；`downloadProject()` 调用导出接口下载 zip
  - `web/diagrams.js` 新增 `project-skeleton`（mini-lank 五层骨架与 15 步对应关系）与 `trace-flow`（事件流 → TraceRecorder → summarize_events），共 16 个图
  - localStorage 键改为 `lank.course.progress.v2` / `lank.course.drafts.v2`；`index.html` 文案同步（搭建路线 / 学习中心副标题 / 页脚）
- 测试与验证：
  - `TestCourse` 4 例（数据完整性与 59 题覆盖、步骤详情/骨架/错误码、项目态执行器（含草稿覆盖、非法路径、超时、黑名单）、导出 zip 内容与 PROGRESS 标注）+ `TestWeb.test_web_course_endpoints`（新接口、旧路径兼容、files 透传、导出 zip 与 400）；全量 **136 tests OK（11 skipped）**
  - CDP 无头浏览器实测：从 0 开始逐个 14 个代码步骤填参考实现 → 隐藏测试通过（5/4/7/7/9/4/6/6/5/4/6/8/5/4）→ 完成并解锁下一步 → 收尾步骤渲染 framework-map + protocol-map 并完成 → 首页 15/15、14 个模块「你已写」；页面无 XP/段位/闯关字样
  - 导出的 zip 解压后独立执行 `python run.py --demo` 返回 0 并写出 `notes/result.txt`（内容 14）
- 文档同步：`README.md`、`content/README.md`、`web/README.md`、`docs/learning-roadmap.md`、`todo.md`、本节；`lankhub` 仍未改动

### 2026-12-22：降低上手难度、把教学做简洁清晰（按反馈）

- 反馈：第一关过不去、难度偏高；教学希望更简洁清晰。
- 讲义重写（`content/course/lessons/01..15.md`）：统一成短结构——「这一步做什么 → 在框架里的位置 → 规则速查（表格）→ 一步步写（带关键代码片段）→ 小例子 → 易错点 → 一句话记住」；删去原讲义里大段重复的框架铺垫、源码对照清单、八股长文（页面「面试怎么问」已有）；第 1 关保留压缩版目录树与主链路图；步骤页渲染跳过讲义一级标题（`renderMarkdown(..., {skipFirstH1: true, keepFirstQuote: true})`），不再与页面大标题重复。讲义总行数 1891 → 1394，单篇字符数约减半。
- 脚手架（`exercises.json` 的 `starter_code`）：14 个模块全部加「第 N 步」编号注释，写明每步做什么、用什么数据结构/函数；第 1 关已给出 `cfg = dict(DEFAULTS)` 这一步，其余保留 `raise NotImplementedError`；14 个 `prompt` 同步精简（规则表格 / 要点），`hints` 保持 3–5 条。
- 失败提示（`hint`）：80 条隐藏测试逐条补中文「怎么改」提示；`lank/course.py` 的 `_build_harness` 将 hint 透传到结果，`run_exercise` 返回 `results[]={name, ok, detail, hint}`（仅失败时带 hint）；`web/app.js` 的 `renderCodeResult` 在未通过行下方显示「怎么改」徽标 + 提示文本（纸墨 + 全屏暗色两套样式），通过后不显示。
- 其他微调：代码区上方引导语精简；`web/app.js` 的 Markdown 渲染支持 `keepFirstQuote` 选项（跳过一级标题但保留开头导语）。
- 测试与验证：`TestCourse.test_exercise_runner` 新增断言（每个 starter 含 TODO 且有 hints、每条测试有 hint、失败结果带 hint、通过结果 hint 为空）；全量 **136 tests OK（11 skipped）**；CDP 实测第 1 关错误实现 → 5 条失败行均显示「怎么改」，参考实现 → 5/5 通过且提示消失，讲义无重复 H1。
- 文档同步：`README.md`、`content/README.md`、`web/README.md`、`todo.md`、本节；`lankhub` 仍未改动。

