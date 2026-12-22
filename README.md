# lank - 私人 AI 终端助手

一个轻量级的私人 AI 终端助手，基于用户日常使用习惯构建专属个性化记忆，支持终端交互与日常琐事任务执行。

> 🚀 **模型选择**: DeepSeek

---

## ✨ 主要特性

### 🎯 三大核心命令

| 命令 | 功能 |
|------|------|
| `lank tui` | 启动 TUI 聊天界面（支持 `/ai` 切换 AI 模式） |
| `lank ai` | 启动 AI 聊天界面（支持工具调用，可带初始问题） |
| `lank web` | 启动项目搭建式学习网页：从零搭建 mini-lank（5 阶段 15 步 / 14 个代码模块 / 80 条隐藏断言 / 结构可视化 / 八股 / 导出可运行项目 + 轨迹 / 记忆 / 评测 / 求职） |
| `lank set` | 交互式配置向导 |

### 🤖 AI 智能助手（`lank ai`，v0.3.0 起接入 ReAct 框架）
- 调用 DeepSeek API 进行智能对话
- **🧭 ReAct 三阶段框架**（`lank/agent/`）：
  - **分类**：简单问答直接回答；复杂业务自动进入规划
  - **PLAN 规划**：任务自动拆解为带验收标准的步骤计划，执行前展示给你确认（`/auto` 可全自动）
  - **ACT 执行**：按计划逐步执行，每步独立上下文 + 步骤验收（防上下文爆炸）
  - **REVIEW 审核**：对照验收标准逐条审核，未达标自动补充步骤重跑
- **工具调用能力**（29 个内置工具 + 动态 MCP 工具）：
  - **按阶段裁剪工具集**（`agent/toolset.py`）：PLAN 仅下发 `submit_plan`/`ask_user`，REVIEW 仅下发 `submit_review`，ACT 排除计划/审核控制工具——避免每次请求全量附带全部工具 schema，也防止审核阶段越权操作
  - **终结型工具提前收尾**：`submit_plan` / `step_done` / `submit_review` 执行成功即结束工具循环，不再多发一轮请求收尾文本
  - **分阶段 token 统计**：`lank run` 结束时输出 规划 / 执行 / 审核 各自 token 用量，便于定位成本大头
  - **可插拔人机交互层（HITL）**：`agent/interaction.py` 统一计划确认 / 工具审批 / 提问 / 终审——TUI/CLI/headless 经 `CallbackInteraction` 包装（行为不变，需确认工具无处理器时 fail-closed 拒绝）；网页可用 `QueuedInteraction` 将请求排队等待外部回传；审批写入 trace 的 `approval` 事件
  - **工作区沙箱**：`file_ops` 默认拒绝越出工作区的路径（绝对路径 / `..` / 符号链接逃逸），拒绝时写 `sandbox_denied` 事件；`workspace_allow_outside` 可加例外目录
  - **外部内容不可信标记**：读文件、命令输出、记忆检索结果喂回模型前包裹 `<untrusted_tool_output>` 并转义伪造闭合标签，配合系统提示词声明防间接提示词注入（`untrusted_output_markers` 可关）
  - **MCP 客户端**：`mcp_client.py` 通过 stdio JSON-RPC 连接配置的外部 MCP Server，`tools/list` 发现的工具注册为 `mcp__<server>__<tool>`（ACT 阶段可用、默认需确认、输出按不可信标记）
  - **本地 RAG 知识库**：`kb.py` 文档切块入库/持久化 + `kb_ingest`/`kb_search`/`kb_list` 工具（带引用、可解释打分、可选本地向量、`lank kb` CLI）
  - **API 工程**：`structured_complete()` 结构化输出（JSON Schema→JSON mode→提示词约束自动降级）、Prompt Cache 命中统计（`cached_tokens`）、`fallback_models` 备用模型降级路由
  - **工具级容错元数据与结构化错误**：`timeout / retryable / readonly / idempotent` + `execute_tool_result()`（错误码/提示/重试次数/耗时；仅只读或幂等工具自动重试）+ 幂等写工具结果缓存
  - **API 韧性**：`resilience.py` 模型级熔断器、本地滑动窗口限流、每日 token 配额（`api_blocked` trace）
  - **RAG 自动评测**：`kb_eval.py` + `lank kb eval <dataset.json>`（Hit@k / Recall@k / MRR / NDCG@k / 关键词覆盖 / 拒答准确率 + 阈值判定）
  - **Subagent 与 Skill 式流程**：`subagent` 工具在独立上下文执行子任务仅回传摘要（防递归、共享预算/审批）；`skills.py` 读取 `~/.lank/skills/<名>/SKILL.md`，系统提示词只放技能索引，模型按需 `load_skill` 渐进加载正文与附带引用文件
  - 📁 **文件操作**：读取、写入、搜索、替换文件内容
  - 💻 **命令执行**：运行终端命令并获取输出（安全升级：危险命令黑名单 + 输出截断 + 白名单）
  - 🔍 **代码分析**：查看项目结构、搜索代码定义
  - 📅 **系统信息**：日期时间、系统信息查询、数学计算
  - 📝 **待办管理**：添加、查看、完成、删除待办事项
  - 🧭 **规划工具**：提交计划、登记步骤完成、向用户提问
  - 🧠 **记忆工具**：`memory_search` / `memory_recall` / `memory_remember` / `memory_forget`
- 带 Rich 渲染的聊天界面，支持流式输出、工具调用确认（可永久放行白名单）

### 🧠 个性化记忆系统（`lank/memory/`）
- 自动保存对话历史 + 跨会话记忆恢复
- **四层记忆架构**：工作记忆（任务内）/ 情景记忆（会话摘要）/ 语义记忆（事实与偏好）/ 程序性记忆（可复用流程，任务成功后自动沉淀、规划时按相关性注入）
- **会话滚动摘要**：会话结束自动总结；长会话按 token 阈值增量压缩
- **自动画像抽取**：从对话中自动学习你的偏好与事实（`memory_auto_extract`），也可显式 `memory_remember`
- **关键词加权检索**：按 相关性×新鲜度×重要性 注入相关记忆（「提前的加载」），近似去重合并
- **可选本地向量检索**：安装 `fastembed` 并开启 `memory_vector_enabled` 后，检索叠加余弦相似度增强（本地 ONNX 推理、零网络 API；未安装自动降级关键词路径）
- TUI 内 `/memory` 命令：查看 / 搜索 / 删除 / 导入导出记忆

### 🌐 项目搭建式学习网页（`lank web`：从零搭建 mini-lank）
- **项目搭建路线（首页 `#/learn`）**：把资料、源码与 59 道八股重新编排成 **5 个阶段 15 步**——先照着 lank 的框架立好骨架，再一块块填代码，直到完整项目能跑；首页直接展示目标项目 `mini-lank` 的**项目蓝图**（7 个骨架文件 + 14 个待补模块，标出第几步写哪个文件、当前进度与下一步），下方是按阶段排列的步骤列表（已完成 / 当前步骤 / 可开始 / 未解锁）
- **VS Code 风格代码编辑器**：每个代码步骤的编辑区做成深色 IDE —— 标题栏 + 文件标签（修改脏标记）+ 面包屑 + 活动栏 + 资源管理器（项目全树，当前文件高亮、骨架文件可点开只读查看、已完成模块打勾、点其他模块直接跳步骤）+ 行号/当前行高亮/真实光标行列状态栏 + Python 语法高亮（基于透明 textarea 叠加高亮层，零构建纯 JS 词法分析）+ 代码缩略图 minimap（点击跳转）+ 运行/重置/参考实现/全屏按钮；**「参考实现」在编辑器右侧以只读并排面板展示**（行号 + 同样的语法高亮 + 关闭按钮，窄屏自动浮层）；**「全屏」铺满视口**（Esc 或再点按钮退出，全屏时测试结果面板收进 IDE 底部、状态栏上方，深色终端风格，退出后归位）；支持 `Tab` / 选中多行 `Tab` 缩进、`Enter` 自动缩进（冒号后 +4）、`Ctrl/⌘+/` 切换注释、`Ctrl/⌘+Enter` 运行测试、`Ctrl/⌘+S` 提示草稿已自动保存
- **低门槛的教学设计**：15 份施工讲义统一为「这一步做什么 / 规则速查 / 一步步写 / 小例子 / 易错点 / 一句话记住」的短结构（去掉重复的框架铺垫、源码对照与八股长文，篇幅约减半；「一步步写」给出关键代码片段）；14 个 starter 带**编号分步 TODO**（第 1 步已给出，其余注明做什么）；80 条隐藏测试各有中文「怎么改」提示，测试失败时直接显示在未通过行下方（通过后不显示）；步骤页讲义不再重复渲染一级标题
- **14 个代码模块（14 步写代码 + 1 步收尾）**：`content/course/project/` 是 mini-lank 骨架（`run.py`、`llm.py` MockLLM、`prompts.py`、`tools/errors.py` 等），`content/course/exercises.json` 是每个模块的题面、starter、隐藏测试与参考实现；每步先读施工讲义（含「一步步写」关键片段）与位置图，再补全目标文件（`config.py` → `types.py` → `context.py` → `tools/__init__.py` → `tools/builtin.py` → `memory.py` → `kb.py` → `trace.py` → `budget.py` → `checkpoint.py` → `resilience.py` → `agent/loop.py` → `cli.py` → `eval.py`）
- **项目态测试执行器**：`lank/course.py` 把「骨架 + 各模块参考实现 + 你已完成步骤的代码草稿 + 本次提交的目标代码」组装到临时项目目录，用子进程 `import` 目标模块逐条执行断言（默认 10s 超时；拦截外部进程/网络/动态执行与危险系统调用）；后续步骤的测试跑在你自己写的前置模块上（未完成或未写过的模块用参考实现补齐），14 个模块共 80 条断言
- **没有 XP / 段位 / 闯关**：完成一步 = 该步隐藏测试全部通过（收尾步骤读完即可）后点「完成这一步」解锁下一步；支持「预览全部步骤」与重置项目进度；项目进度、代码草稿、八股掌握度存本机 `localStorage`
- **导出可运行项目**：`POST /api/project/export` 把当前已完成的模块打包成 `mini-lank.zip`（未完成模块由参考实现补齐，`PROGRESS.md` 标注「你的实现 / 参考实现补齐」），解压后 `python run.py --demo` 离线跑通「计算 → 写文件 → 读回 → 回答」
- **结构可视化**：`web/diagrams.js` 16 个交互图（新增 `project-skeleton` 项目骨架全貌、`trace-flow` 轨迹事件流；含 ReAct 循环、三阶段状态机、工具循环、上下文预算、记忆分层、RAG 流水线、预算恢复、安全防线、API 韧性、评测闭环、协议地图、框架对照、全栈蓝图），支持点步骤或「播放流程」高亮联动
- **资料库与实验室保留**：概念卡（Markdown + 关联源码弹窗）、八股题库（每步对应题目放在「面试怎么问」折叠区，与题库进度互通）、任务轨迹、记忆解释、评测报告、求职指南
- **纯标准库 + 无构建**：`lank/web_server.py` + `lank/course.py` + `web/`（`index.html` / `styles.css` / `app.js` / `diagrams.js`），不依赖 rich / prompt_toolkit / openai 也能启动
- **视觉风格对齐 lankhub**：纸白底（`#ffffff`）+ 墨色宋体排版（`#1a1510`）+ 细灰描边卡片 + 墨色主按钮 + 深墨代码块 + 朱红印章点缀；设计变量、组件对照与合并到 Next.js + Tailwind 的映射见 [`web/README.md`](web/README.md)
- **JSON API**：`/api/course`、`/api/course/steps/<id>`（兼容旧 `/api/course/levels/<id>`）、`/api/course/scaffold?path=`、`POST /api/code/run`（`{exercise_id, code, files?}`）、`/api/exercises/<id>/solution`、`POST /api/project/export`，以及 `/api/concepts[/<slug>]`、`/api/quiz`、`/api/sources`、`/api/career`、`/api/code`（只读仓库源码片段，路径边界校验）、`/api/runs[/<id>]`、`POST /api/runs/start`、`/api/memory/explain`、`/api/eval/reports`
- **隔离运行**：默认只监听 `127.0.0.1`；网页发起的 Agent 任务在 `~/.lank/web_workspaces/<run_id>/` 运行（不改用户工作目录、不写程序性记忆、AutoInteraction 自动确认、同一时刻仅一个任务），结果写入常规 trace 可回放
- **复用而非重写**：直接读取 `content/`（含 `course/`）、`~/.lank/runs/`、`~/.lank/evals/`，与 CLI 共用同一套 `summarize_events` / `explain_retrieval` / `compare_reports`
- 定位：先在 lank 仓库内本地体验与审核；后续由你自行合并进 lankhub 站点（本项目不修改 lankhub）

### 🔭 任务轨迹与回放（`lank runs`，v0.3.0 P0）
- **结构化 trace 事件流**：每次任务自动记录 `run_start` / 阶段起止 / 计划生成与确认 / 步骤起止（含耗时）/ 工具调用与结果（含拒绝原因、耗时）/ 审核判定 / `run_end`（含总耗时与分阶段 token），追加写入 `~/.lank/runs/<run_id>.jsonl`
- **回放命令**：`lank runs list` 查看最近任务（状态、耗时、tokens、步骤、目标）；`lank runs show <run_id>` 按时间线回放；都支持 `--json`（供脚本 / 后续网页直接消费）
- **标识与提示**：`AgentResult.run_id` 标识本次任务；`lank run` 结束会提示回放命令；`trace_enabled` 可关闭落盘
- `runs_cli.py` 纯标准库实现，网页后端可复用同一份 `summarize_events` / `format_event`

### 🧱 工作区沙箱与注入防护（v0.3.0 P1-4）
- **工作区沙箱**：`tools/file_ops.py` 的 `_resolve_path()` 先 `realpath` 规范化（展开 `~`、消解 `..` 与符号链接），再判断是否位于工作区内；越界抛 `WorkspaceSandboxError`，工具返回 `⛔` 说明并 fail-closed（`ok=False`）
  - 配置 `workspace_sandbox`（默认 `true`）可关闭；`workspace_allow_outside` 为额外允许访问的目录列表
  - 拒绝写入 trace `sandbox_denied`（tool / path / workspace / reason），`lank runs show` 可回放审计
- **外部内容不可信标记（间接提示词注入防护）**：`agent/untrusted.py`
  - 工具元数据 `untrusted_output`（默认 `true`；计划/待办/系统信息/记忆写入等控制类工具为 `false`）
  - 喂回模型的 tool 消息包裹 `<untrusted_tool_output tool="...">...</untrusted_tool_output>`，内容里自带的同名标签会被转义（防伪造闭合标签逃逸）；展示回调与终结文本保持原始结果
  - PLAN / EXEC / REVIEW 与默认聊天系统提示词追加「外部内容安全」说明（`untrusted_output_markers`，默认 `true`）
  - 边界：`execute_command` 的 shell 命令本身不做路径 jail，仍由黑名单 + 确认门/审批控制，上线需 OS/容器级隔离

### 🧠 Subagent 与 Skill 式流程（v0.3.0 P2）
- **Subagent（`tools/subagent_tools.py`）**：
  - `subagent(task)` 只把 `task` 作为子智能体唯一用户消息（不共享父对话历史），内部复用父 `AIClient` 但与父级共享任务预算/用量统计；父级只收到「摘要 + 工具数/tokens 增量/耗时」统计
  - 子智能体工具集排除 `subagent / submit_plan / get_plan / step_done / submit_review / ask_user`（防递归委派、防等待用户、防自己提交计划/审核）；另有 `subagent_max_depth`（默认 1）深度护栏
  - 子智能体内部工具确认走父级 `Interaction.confirm_tool`；`subagent_enabled=false` 可关闭；摘要受 `subagent_result_max_chars`（默认 2000）限制
  - trace 写 `subagent_start / subagent_end`（task 预览、depth、tokens_used、耗时、摘要预览；嵌套内部事件仍落入同一 run 便于回放）
  - 失败以结构化 `ToolError` 返回：`subagent_disabled / subagent_depth_exceeded / subagent_unavailable / subagent_failed`
- **Skill 式流程（`skills.py` + `tools/skill_tools.py` + `skill_cli.py`）**：
  - 用户级技能目录 `~/.lank/skills/<技能名>/SKILL.md`（兼容 `skill.md / SKILL.markdown`；frontmatter 简单解析 `name / description / tags`，不依赖 PyYAML）
  - 渐进式披露（三级）：PLAN / EXEC / SUBAGENT / 默认聊天系统提示词只注入技能索引（名称 + 一句话描述，受 `skill_index_max_chars` 限制）→ `load_skill(name)` 读取完整流程（受 `skill_max_chars` 限制）→ `load_skill(name, reference="references/xxx.md")` 按需读取技能目录下的附带引用文件（清单自动列在技能正文中）
  - 安全：技能名仅允许字母数字/中文/`_`/`-`；技能与引用文件解析路径必须仍在 `SKILLS_DIR` / 技能目录内（防路径穿越/符号链接逃逸），引用文件跳过二进制/超大文件；技能工具 `readonly=True`、`untrusted_output=False`；trace 写 `skill_load`（含 reference）
  - CLI：`lank skill list [--json]`、`lank skill show <name> [--reference <path>] [--json]`
  - 与程序性记忆的边界：程序性记忆是任务成功后自动沉淀的步骤摘要（`procedures.json`）；Skill 是用户/团队显式编写的可复用流程指引（`SKILL.md` + 可选引用文件）
- 配置：`subagent_enabled=true`、`subagent_max_depth=1`、`subagent_result_max_chars=2000`、`subagent_prompt=""`、`skills_enabled=true`、`skill_index_max_chars=1500`、`skill_max_chars=6000`

### 🧯 工具级容错与结构化错误（v0.3.0 P2）
- **工具元数据**：`register_tool(..., timeout=None, retryable=False, readonly=False, idempotent=None)`；只读工具默认幂等；内置只读工具（读文件/搜索/列目录/计算/检索/kb_search/计划查看等）标 `readonly=True`，`write_to_file`、`kb_ingest` 标 `idempotent=True`；MCP 工具的 `annotations`（`readOnlyHint / idempotentHint / destructiveHint`）自动映射，破坏性提示 → `danger_level=2`
- **结构化执行结果**：`execute_tool_result(name, args)` 返回 `ToolExecutionResult{ok, output, error: ToolErrorInfo(code, message, hint, retryable), tool, attempts, duration_ms}`；`execute_tool()` 保持 `(bool, str)` 兼容，错误文本格式为 `错误[code]: message` + `提示: hint`
- **错误分类**：`unknown_tool / invalid_arguments / sandbox_denied / timeout / execution_error`（MCP 另分 `timeout / mcp_error / mcp_tool_error`）；工具可主动抛 `ToolError(message, code, hint, retryable)` 做业务级错误分类
- **超时执行**：声明 `timeout` 的工具用守护线程等待上限判超时（无法强杀线程，阻塞会留在后台；MCP 仍要求协议级 `mcp_call_timeout`）
- **安全重试**：仅当 `retryable=True` 且（`readonly` 或 `idempotent`）且错误可重试时，按 `tool_max_retries`（默认 1，0=不重试）自动重试；非幂等写工具绝不自动重试；重试写 trace `tool_retry`，`tool_result` 事件记录 `error_code / attempts`，`lank runs show` 显示 `fail[code]`
- 失败的工具结果不再包裹不可信标记（错误由运行层生成）；成功的外部工具结果仍包裹
- **幂等写工具结果缓存**：`idempotent=True` 且非只读的工具成功后按 `hash(工具名+工作目录+规范化参数)` 缓存结果（TTL `tool_idempotency_ttl` 默认 300s、上限 `tool_idempotency_cache_max` 256、`tool_idempotency_enabled` 可关）；重复调用直接返回缓存（`ToolExecutionResult.cached=True`，trace `tool_idempotent_hit`，`tool_result.cached`），不重复执行副作用；只读工具不缓存（防过期读）；缓存仅进程内，不跨进程持久化
- 边界：无跨进程/持久化幂等键存储、无按工具令牌数配额

### 📚 本地 RAG 知识库（v0.3.0 P2）
- **索引与切块（`lank/kb.py`）**：文本/文件/目录 → 段落优先合并、超长段落滑窗、相邻块重叠（`kb_chunk_size` 默认 800、`kb_chunk_overlap` 默认 120）→ 持久化 `~/.lank/kb/index.json`（原子写 + 线程锁），按 `doc_id` 幂等覆盖；目录导入过滤文本后缀、跳过隐藏/依赖目录，单文件 `kb_max_file_bytes` 上限
- **检索（`kb_search`）**：关键词覆盖率（英文词 + 中文 2-gram）+ 短语命中加权；`kb_vector_enabled=true` 且本地 fastembed 可用时按 `0.7*keyword + 0.3*semantic` 混合，不可用自动降级；返回 `score / explain（keyword_relevance、phrase_match、semantic）/ doc_id / title / source / chunk_index / text`
- **引用与安全**：`format_search_results()` 输出 `[1]《标题》 (doc=..., source=..., chunk #..., score=...)` 强制按编号引用；`kb_search` 输出按不可信外部内容标记；`kb_ingest` 文件路径走工作区沙箱（越界写 `sandbox_denied`）、写入索引默认需确认
- **工具与 CLI**：`kb_ingest(path?/text?/title?/doc_id?)`、`kb_search(query, top_k?)`、`kb_list()`（仅 ACT 阶段可用）；`lank kb ingest|search|list|delete|clear --yes`（`--json` 可脚本消费）
- **可观测**：trace 写 `kb_ingest` / `kb_retrieve`（含 hits、top、citations），`lank runs show` 可回放检索引用
- **自动评测（`kb_eval.py` + `lank kb eval <dataset.json>`）**：固定问答集上计算 Hit@k / Recall@k / MRR / NDCG@k / 片段关键词覆盖 / 拒答（无命中）准确率；支持 `thresholds` 阈值判定（不达标退出码 1）与 `--json`、`--top-k`；失败用例标注「未检索到期望文档」或「拒答用例误召回」，区分检索与生成问题
- 边界：无 BM25/IDF、无 Rerank 模型、无 PDF/OCR、多集合隔离；定位为最小可跑可离线验证的 RAG 教学实现

### 🧰 API 工程（v0.3.0 P2）
- **结构化输出（`AIClient.structured_complete`）**：`response_format=json_schema`（`structured_output_strict` 可配）→ 供应商 400 时自动降级 `json_object` → 仅提示词约束，并写 trace `structured_output_degraded`；`parse_json_content()` 容忍 ```json 围栏；`validate_json_schema()` 校验 type/required/properties/items/enum；失败返回 `(False, None, error)`
- **Prompt Caching 统计**：`extract_usage()` 统一解析 OpenAI `prompt_tokens_details.cached_tokens` 与 DeepSeek `prompt_cache_hit_tokens`；`AIClient.total_cached_tokens` / `usage_summary()` 显示命中率；`utils.record_token_usage(..., cached_tokens=)` 落盘 `stats.json`，`/stats` 显示缓存命中与占输入比例
- **模型降级路由**：配置 `fallback_models`（列表或字符串）；主模型重试耗尽且错误可降级（429/5xx/连接/超时/模型或上下文相关 400）时按序切换备用模型，写 trace `model_fallback`，成功后粘性使用（`self.model` 切换）；401 不重试不降级
- **熔断 / 限流 / 每日配额（`lank/resilience.py`）**：
  - `CircuitBreaker`：同一模型连续失败达 `circuit_breaker_threshold`（默认 5，0 关闭）后打开，冷却 `circuit_breaker_cooldown`（默认 60s）后转 half-open 只放行一个探测请求；成功恢复 closed、失败重新打开；熔断期间不发请求并写 trace `api_blocked`（`reason=circuit_open`），若有备用模型则尝试降级
  - `RateLimiter`：本地滑动窗口限流 `api_rate_limit_rpm`（默认 0 不限，窗口 60s），超限直接拒绝不发请求并写 `api_blocked`（`reason=rate_limit`）
  - 每日 token 配额 `api_daily_token_quota`（默认 0 不限）：按 `stats.json` 当日 tokens 检查，超限跳过请求并写 `api_blocked`（`reason=quota`）
  - 错误经 `_format_error` 转为可读中文提示（熔断中剩余秒数 / 速率上限 / 配额已用与上限）
- **流式兼容**：流式默认带 `stream_options.include_usage`；供应商 400 时去参重试一次（不影响 `response_format` 等其他参数）
- 边界：熔断/限流按 AIClient 实例进程内生效（不跨进程共享/持久化）；结构化输出解析/校验失败当前不自动修复重试；未实现按 token 计费/精确费用核算

### 🔌 MCP 客户端（v0.3.0 P1-5）
- **最小 stdio MCP 客户端（纯标准库）**：`lank/mcp_client.py` 拉起外部 MCP Server 子进程，按行分隔 JSON-RPC 2.0 完成 `initialize` → `notifications/initialized` → `tools/list`（自动跟随 `nextCursor` 分页）→ `tools/call`；所有请求带超时，读取线程 + 队列避免阻塞
- **工具接入**：发现的工具注册为 `mcp__<server>__<tool>`（清洗非法字符、超长截断哈希），输入 JSON Schema 映射为 lank 参数定义（枚举写入描述）；仅在 ACT 阶段可用（PLAN/REVIEW 仍只给控制工具）
- **安全默认**：MCP 工具 `approval="confirm"`（走确认门/白名单/auto_mode）、`untrusted_output=True`（结果包裹不可信标记）、`category="mcp"`；`annotations` 的 `readOnlyHint/idempotentHint/destructiveHint` 映射到 `readonly/idempotent/retryable/danger_level`；错误以 `ToolError` 分类（`mcp_error / mcp_tool_error / timeout`）；trace 里通过常规 `tool_call` / `tool_result` 可回放
- **失败隔离**：单个服务器启动/握手/列表失败只记录在报告与日志，不影响主流程；配置 `mcp_enabled=false` 全局关闭
- **查看命令**（纯标准库）：
  - `lank mcp list [--json]` 查看已配置服务器、协议版本与发现到的工具
  - `lank mcp tools [server] [--json]` 查看工具注册名、原始名、描述与参数
  - 示例配置：
    ```json
    "mcp_servers": {
      "demo": {"command": "python", "args": ["path/to/server.py"], "cwd": "", "env": {}}
    }
    ```
- **加载时机**：`lank tui / ai / run / resume / eval` 启动时自动连接并注册（无配置零开销）；`lank mcp` 命令执行完会关闭本次连接，不留下子进程
- 边界：目前实现 stdio 传输与 Tools 能力（未实现 Streamable HTTP、Resources/Prompts 读取、动态 `tools/list_changed` 热更新）

### ♻️ 断点恢复（`lank resume`，v0.3.0 P1-3）
- 关键节点持久化任务状态到 `~/.lank/runs/<run_id>.state.json`：计划快照（步骤状态/结果）、`status`、`working_dir`、`review_rounds_used`
- `status` 取值：`running / paused / done / failed / abandoned / rejected / resumed`；`running / paused` 且计划有步骤 → 可恢复
- 超预算/超时中止时状态为 `paused`；`AgentLoop.resume(run_id)` 生成新 `run_id` 接续（跳过规划与计划确认），只执行 PENDING 步骤并进入 REVIEW；旧 run 标记 `resumed` + `resumed_by`
- 新 run 的 trace 写 `run_start(resumed_from=旧id)` 与 `plan_resumed`；`lank runs list` 对可恢复任务标 `[可恢复]` 并提示 `lank resume <id>`，已接续的标 `[已接续->新id]`
- CLI：`lank resume <run_id> [--cwd DIR]`（默认回到原工作目录；非交互执行）；状态损坏/不存在/无需恢复时给出明确错误

### 🛡️ 任务级预算与超时（v0.3.0 P1-2）
- 配置 `run_max_tokens`（默认 200000，0=不限制）与 `run_timeout_seconds`（默认 1800，0=不限制）
- 检查点：阶段边界、每个步骤开始前（Executor）、以及**每次 API 请求前**（AIClient 通过活动 RunBudget 拦截，超限不再发请求）
- 超限时：不再开始新步骤，保留已完成步骤汇总，返回 `success=False` 与中止说明（`可继续查看已完成部分`）；trace 写 `run_aborted` 事件（reason、已用/上限 tokens、耗时、完成步数），`lank runs` 列表标记为 `中止(max_tokens)` 等
- 兼容：未安装 openai 时也提供同名占位异常类，确保错误处理路径不会二次崩溃

### 🔬 上下文与记忆可解释性（v0.3.0 P1）
- **上下文构成**：每次模型请求写 `llm_request` 事件——`system / tools schema / messages` 各角色字符数、工具数量、总字符数（`context_breakdown()` 纯函数，可离线复算）
- **截断可见**：工具输出被 `tool_output_limit` 截断时写 `tool_truncated` 事件（原始/保留字符数、上限）
- **记忆检索可解释**：
  - `memory.retriever` 的 `search_*` 结果附带 `explain`（相关性/关键词/语义/新鲜度/重要性分量）
  - 新增 `explain_retrieval(query)` 返回候选明细、评分权重、入选条目与最终注入文本/是否截断
  - 检索与注入在当前 run 内写 `memory_retrieve` / `memory_inject` 事件；AgentLoop 也会记录调用方传入的记忆注入（`source=caller`）
  - 新增命令 `lank memory explain <查询>`（`--json` / `--full` / `--top-k`）查看「为什么召回了这条 / 注入了什么」

### 🧪 任务级评测（`lank eval`，v0.3.0 P0-3）
- **固定评测集 + 客观断言**：支持 `file_exists`（可 `non_empty`）/`file_contains`（可多关键词、忽略大小写）/`file_not_contains`/`command`（退出码 + stdout 包含；`{python}` 自动替换当前解释器）
- **隔离工作区**：每个任务在独立临时目录里跑完整 AgentLoop（`working_dir_override` 同时覆盖 `get_working_dir` 与 cwd），默认结束后清理；`--keep` / `--workdir` 可保留产物；评测不写程序性记忆
- **报告与对比**：输出任务通过率、逐条断言明细、耗时与 token（总分 + 分阶段）；自动与同评测集上一次报告对比（通过率 pp、token/耗时增减、新增通过/失败任务）
- **历史与机读**：报告追加到 `~/.lank/evals/<suite>.jsonl`；`--json` 输出 `{report, comparison}`；默认评测集 `evals/smoke.json`（3 个任务）
- **CLI**：`lank eval [suite|路径] [--task ID]... [--model NAME] [--keep] [--workdir DIR] [--json] [--no-save]`、`lank eval --list`

### 🎨 全屏聊天界面（`lank tui` / `lank ai`）
- **输入框固定在屏幕最底部**，消息内容向上滚动堆积（不再清屏闪烁）
- **历史可回看**：`PageUp` / `PageDown` 向上/向下翻看历史消息
- 消息区实时渲染：用户消息、AI 流式输出、工具调用、计划与审核状态
- 普通 / AI 双模式（`/ai` 切换），AI 模式走 ReAct 框架（AgentLoop 后台线程执行）
- 工具确认 / 提问在输入框内完成（y=允许 / n=拒绝 / a=总是允许加入白名单）
- 5 套主题配色、命令历史和智能提示

### 🎪 更多功能
- **🎨 主题系统**：5 种主题（默认/暗色/赛博朋克/黑客/日落），`/theme <name>` 实时切换
- **📊 使用统计**：`/stats` 查看会话数、消息数、工具调用次数与 token 用量
- **💾 对话导出**：`/export` 导出为 Markdown 或 JSON
- **🔄 版本检查**：`/update` 检查 GitHub 最新版本
- **📝 待办管理**：`/todo` 在聊天中直接管理待办
- **🔀 模型切换**：`/model` 查看和切换 AI 模型

---

## 🛠️ 技术栈

- **Python 3.8+**
- **rich >= 12.0** - 终端美化和格式化输出
- **prompt_toolkit >= 3.0** - 交互式命令行输入
- **openai >= 1.0.0**（可选）- AI API 调用
- **fastembed**（可选）- 本地向量嵌入检索增强；未安装时记忆检索自动降级为关键词路径

---

## 📦 安装方法

### 方式一：直接运行（推荐用于测试）

```powershell
cd d:\aboutWork\lank
pip install -r requirements.txt
python -m lank tui
```

### 方式二：Windows 快捷方式

```powershell
.\lank.cmd tui
```

### 方式三：安装为全局命令（推荐长期使用）

```powershell
pip install --user .
# 或安装全部功能（含 AI）
pip install --user ".[all]"
```

---

## 🎮 使用方法

### 启动 TUI 聊天界面

```powershell
lank tui
```

在 TUI 中（全屏聊天界面，输入框固定底部）：
- 输入 `/ai` 切换到 AI 智能模式（需先配置 API Key）
- 输入 `/normal` 切换回普通聊天模式
- 按 `PageUp` / `PageDown` 回看当前对话历史（`Ctrl+Home`/`Ctrl+End` 跳顶/底）
- 输入 `/history` 查看历史会话列表，`/resume <ID>` 恢复之前的聊天记录继续对话
- 输入 `/help` 查看所有命令
- 输入 `/clear` 清空对话
- 输入 `/save` 保存对话
- 输入 `/export [json]` 导出对话
- 输入 `/stats` 查看使用统计
- 输入 `/theme [名称]` 显示或切换主题
- 输入 `/model [名称]` 显示或切换 AI 模型
- 输入 `/todo list|add|done|del` 管理待办
- 输入 `/auto` 切换自动模式（计划自动确认、审核自动通过）
- 输入 `/memory [list|search|del|export|import]` 管理长期记忆
- 输入 `/update` 检查更新
- 输入 `exit` 退出

### 启动 AI 聊天界面

```powershell
# 直接启动 AI 聊天界面（交互式）
lank ai

# 带初始问题启动
lank ai 你好
lank ai 帮我读一下当前目录的文件
lank ai 帮我计算 123 * 456
```

在 AI 聊天界面中（同样为全屏界面，输入框固定底部）：
- 输入 `/clear` 清空对话历史
- 按 `PageUp` / `PageDown` 回看当前对话历史
- 输入 `/history` 查看历史会话，`/resume <ID>` 恢复之前的聊天记录
- 输入 `/auto` 切换自动模式（计划自动确认、审核自动通过）
- 输入 `/help` 查看所有命令
- 输入 `/save` 保存对话
- 输入 `/stats` 查看使用统计
- 输入 `/theme [名称]` 显示或切换主题
- 输入 `/model [名称]` 显示或切换 AI 模型
- 输入 `/export [json]` 导出对话
- 输入 `/todo list|add|done|del` 管理待办
- 输入 `/memory [list|search|del|export|import]` 管理长期记忆
- 输入 `/update` 检查更新
- 输入 `exit` 退出

> 💡 **复杂任务流程**：输入一个复杂需求（如"帮我搭一个 Python 项目脚手架"），
> AI 会先展示执行计划（步骤 + 验收标准），确认后逐步执行，最后自动审核交付；
> 审核不达标会自动补充步骤重跑。`/auto` 开启后全程无需确认。
> **执行全程实时显示进度**：`⏳ 步骤 X/Y` → `❓ 工具确认` → `🔧 正在执行工具` → 工具结果 → `✅ 步骤完成`，
> 长线任务不会"黑屏无反馈"。

### 非交互运行（`lank run`）

把一整段任务喂进去，自动跑完 PLAN→ACT→REVIEW 全流程并把产物落盘，全程无需人工确认
（危险命令黑名单仍然生效）。适合可复现地跑长任务 / 基准测试 / 演示：

```powershell
# 任务可以是文件路径（读其内容）或直接文本；--cwd 指定工作目录（读写/命令都在此进行）
lank run 任务说明.md --cwd D:\some\workdir
lank run "帮我分析 data.csv 并生成图表和报告"
```

> 💡 长任务会按「产出物驱动」自动拆步（读数据 → 写脚本 → 运行产出 .png/.csv → 汇总），
> 默认已对工具输出/命令输出/工具轮数设了较紧的上限以省 token；如需更深推理可在
> `lank set` 里调大 `max_tokens` / `cmd_timeout`。

### 查看任务轨迹

```powershell
lank runs list              # 最近任务（--limit N 限制条数，--json 输出 JSON）
lank runs show <run_id>     # 回放事件流（--json 输出原始事件列表）
```

### 恢复中断的任务

```powershell
lank runs list                 # 看哪个任务标了 [可恢复]
lank resume <run_id>           # 从原工作目录继续未完成步骤
lank resume <run_id> --cwd DIR # 指定工作目录恢复
```

### 解释记忆检索

```powershell
lank memory explain 架构设计          # 查看各候选打分明细、入选与最终注入文本
lank memory explain 架构设计 --json --full   # 完整 JSON / 完整注入文本
```

### 运行评测

```powershell
lank eval                      # 运行默认 smoke 评测集（需已配置 API Key）
lank eval --list               # 列出可用评测集
lank eval smoke --keep         # 保留每个任务的工作区产物
lank eval smoke --task hello_file --model deepseek-v4-flash --json
```

> 评测集格式与断言类型说明见 `lank/eval_runner.py` 顶部注释；默认冒烟集位于 `evals/smoke.json`。
> 退出码：0 全部通过；1 有任务未通过；2 参数/配置错误。适合改提示词或换模型前后各跑一次对比。

### 启动学习网页（`lank web`）

```powershell
lank web                       # 默认 http://127.0.0.1:8765/，自动打开浏览器
lank web --port 9000 --no-open # 自定义端口、不自动打开
```

> 首页是 **从零搭建 mini-lank** 项目路线：5 个阶段 15 步，先看项目蓝图，再逐步读施工说明、看结构可视化、补全目标文件并运行隐藏测试；测试全部通过后点「完成这一步」解锁下一步（进度与草稿存浏览器 localStorage，可「预览全部步骤」或重置）。全部完成后可「下载项目 zip」，解压运行 `python run.py --demo`。其余页面保留为资料库/实验室：概念卡、八股题库、任务轨迹、记忆解释、评测报告、求职指南。
> 网页发起 Agent 任务需要已配置 API Key；未配置时会快速失败并在轨迹中说明原因。任务在 `~/.lank/web_workspaces/<run_id>/` 独立执行，不会改动你的工作目录与长期记忆。

### 配置管理

```powershell
# 交互式配置向导
lank set

# 查看当前配置
lank set show

# 设置 API Key
lank set set api_key sk-your-key-here

# 获取配置项
lank set get model

# 重置配置
lank set reset
```

---

## 🔧 配置项

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `api_key` | DeepSeek API 密钥 | - |
| `api_base` | API 地址 | `https://api.deepseek.com` |
| `model` | 模型名称 | `deepseek-v4-flash` |
| `user_name` | 用户称呼 | `用户` |
| `ai_name` | AI 名称 | `LANK` |
| `temperature` | 温度参数 (0-2) | `0.7` |
| `max_tokens` | 最大 Token 数 | `4096` |
| `system_prompt` | 系统提示词 | 内置默认提示词 |
| `theme` | 界面主题 | `default` |
| `safe_mode` | 安全模式（危险操作前确认） | `true` |
| `working_dir` | 工作目录 | 当前目录 |
| `memory_enabled` | 记忆功能 | `true` |
| `max_history` | 最大历史记录数（会话滑动窗口） | `100` |
| `auto_mode` | 自动模式（计划自动确认、审核自动通过） | `false` |
| `test_mode` | 测试/演示模式（工具免确认、计划终审自动通过；危险命令黑名单仍拦截） | `false` |
| `max_plan_steps` | 单计划最大步骤数 | `8` |
| `max_review_rounds` | 审核未达标最大迭代轮数 | `2` |
| `max_tool_rounds` | 单次请求最大连续工具调用轮数 | `25` |
| `plan_prompt` / `exec_prompt` / `review_prompt` | 覆盖各阶段系统提示词（支持字面花括号） | - |
| `tool_output_limit` | 工具结果截断字符数 | `4096` |
| `tool_max_retries` | 可重试且只读/幂等工具失败后的自动重试次数（0=不重试） | `1` |
| `api_rate_limit_rpm` | 本地 API 速率限制（每分钟最大请求数，0=不限） | `0` |
| `api_daily_token_quota` | 每日 token 用量配额（0=不限；按 stats.json 当日 tokens） | `0` |
| `circuit_breaker_threshold` | 同一模型连续失败多少次后熔断（0=关闭） | `5` |
| `circuit_breaker_cooldown` | 熔断冷却秒数（冷却后 half-open 探测一次） | `60` |
| `tool_idempotency_enabled` | 幂等写工具结果缓存开关 | `true` |
| `tool_idempotency_ttl` | 幂等结果缓存有效期（秒；0=不缓存） | `300` |
| `tool_idempotency_cache_max` | 幂等结果缓存最大条目数 | `256` |
| `cmd_output_limit` | 命令输出截断字符数 | `6144` |
| `cmd_timeout` | 命令执行超时（秒） | `60` |
| `cmd_allowlist` | 命令白名单（可自动执行） | `[]` |
| `api_max_retries` | API 429/5xx 退避重试次数 | `2` |
| `workspace_sandbox` | 文件工具工作区沙箱（拒绝访问工作区外路径；`false` 关闭） | `true` |
| `workspace_allow_outside` | 沙箱例外目录列表（绝对路径或 `~` 路径） | `[]` |
| `untrusted_output_markers` | 工具结果包裹不可信标记 + 系统提示词安全声明 | `true` |
| `mcp_enabled` | 是否加载 `mcp_servers` 中的外部 MCP 工具 | `true` |
| `mcp_servers` | MCP 服务器配置 `{name: {command, args, cwd?, env?, enabled?}}` | `{}` |
| `mcp_connect_timeout` | MCP 握手 / `tools/list` 超时（秒） | `20` |
| `mcp_call_timeout` | MCP `tools/call` 单次超时（秒） | `60` |
| `fallback_models` | 主模型重试耗尽后按序降级的备用模型列表（成功切换后粘性使用） | `[]` |
| `structured_output_mode` | 结构化输出起始模式：`json_schema` / `json_object` / `none`（400 自动降级） | `json_schema` |
| `structured_output_strict` | `json_schema` 模式是否传 `strict=True` | `true` |
| `kb_top_k` | `kb_search` 默认返回片段数 | `5` |
| `kb_chunk_size` | RAG 切块最大字符数 | `800` |
| `kb_chunk_overlap` | RAG 相邻块重叠字符数 | `120` |
| `kb_max_file_bytes` | 单文件入库大小上限（字节） | `2097152` |
| `kb_vector_enabled` | RAG 检索叠加本地向量增强（需 fastembed，复用 memory/vector.py） | `false` |
| `subagent_enabled` | 是否允许 `subagent` 工具创建独立上下文子智能体 | `true` |
| `subagent_max_depth` | 子智能体嵌套深度上限（1=禁止递归委派） | `1` |
| `subagent_result_max_chars` | 子智能体回传父级的摘要字符上限 | `2000` |
| `subagent_prompt` | 覆盖 SUBAGENT_PROMPT | `""` |
| `skills_enabled` | 是否加载 `~/.lank/skills` 下的 SKILL.md 技能 | `true` |
| `skill_index_max_chars` | 注入系统提示词的技能索引字符上限 | `1500` |
| `skill_max_chars` | `load_skill` 读取完整流程的字符上限 | `6000` |
| `memory_summary_max_chars` | 会话摘要长度上限 | `2000` |
| `memory_long_session_threshold` | 长会话增量总结 token 阈值 | `20000` |
| `memory_top_k` | 记忆检索注入条数 | `5` |
| `memory_relevance_weight` / `memory_freshness_weight` / `memory_importance_weight` | 检索评分权重 | `0.4` / `0.3` / `0.3` |
| `memory_max_facts` | 语义记忆容量上限 | `200` |
| `memory_auto_extract` | 会话后自动抽取画像 | `true` |
| `memory_profile_top_k` | 注入提示词的用户画像事实条数上限 | `12` |
| `memory_max_inject_chars` | 记忆注入文本总长上限（防 token 炸弹） | `2500` |
| `memory_dedup_similarity` | 事实近似去重相似度阈值 | `0.85` |
| `memory_procedural_enabled` | 任务成功后沉淀可复用流程（程序性记忆） | `true` |
| `memory_procedure_top_k` | 规划阶段注入可复用流程条数上限 | `3` |
| `memory_vector_enabled` | 启用本地向量检索增强（需 fastembed，未装自动降级） | `false` |
| `memory_vector_model` | 本地嵌入模型名 | `Xenova/all-MiniLM-L6-v2` |
| `max_step_context_chars` | 单步工具循环上下文累计字符预算护栏 | `120000` |
| `planner_history_chars` | 规划阶段携带的历史对话字符预算（多轮对话防历史膨胀） | `8000` |
| `trace_enabled` | 任务轨迹 trace 落盘（`~/.lank/runs/<run_id>.jsonl`） | `true` |
| `run_max_tokens` | 单任务 token 预算上限（0=不限制；超限中止并保留已完成步骤） | `200000` |
| `run_timeout_seconds` | 单任务墙钟超时秒数（0=不限制） | `1800` |

---

## 📝 示例

### 文件操作
```powershell
> lank ai 帮我创建一个 hello.py 文件，打印 "Hello LANK"
🔧 AI 调用工具: write_to_file
✅ 已写入文件: hello.py

> lank ai 读取 hello.py 的内容
📄 文件内容:
1 | print("Hello LANK")
```

### 命令执行
```powershell
> lank ai 查看当前目录有哪些文件
🔧 AI 调用工具: list_files
📁 src/
📄 README.md
📄 hello.py
```

### 待办管理
```powershell
> lank ai 帮我添加一个待办：完成项目文档
✅ 已添加待办 [#1]: 完成项目文档

> lank ai 显示我的待办列表
📋 待办事项列表
⬜ [#1] 🟡 完成项目文档
```

---

## 🗂️ 项目结构

```
lank/
├── lank/
│   ├── __init__.py          # 包初始化（版本号）
│   ├── __main__.py          # 主入口
│   ├── cli.py               # CLI 命令处理 + AI 聊天界面（ReAct 接入）
│   ├── config.py            # 配置管理（lank set，带缓存）
│   ├── tui.py               # TUI 聊天界面
│   ├── ai_client.py         # AI 客户端（DeepSeek API + 工具循环 + 重试）
│   ├── logs.py              # 日志系统（~/.lank/logs/）
│   ├── utils.py             # 工具函数（主题/统计/导出/原子写）
│   ├── runs_cli.py          # `lank runs` 轨迹查看/回放（纯标准库）
│   ├── eval_runner.py       # ★ 任务级评测核心（评测集/断言/隔离工作区/报告对比）
│   ├── eval_cli.py          # `lank eval` 命令与报告渲染（纯标准库）
│   ├── memory_cli.py        # `lank memory explain` 记忆检索解释（纯标准库）
│   ├── resume_cli.py        # `lank resume` 断点恢复命令（纯标准库）
│   ├── mcp_client.py        # ★ MCP 客户端（stdio JSON-RPC：握手/列表/调用/注册工具）
│   ├── mcp_cli.py           # `lank mcp list|tools` 命令（纯标准库）
│   ├── kb.py                # ★ 最小 RAG 知识库（切块/入库/检索/引用/explain）
│   ├── kb_eval.py           # ★ RAG 检索自动评测（Hit/Recall/MRR/NDCG/关键词/拒答）
│   ├── kb_cli.py            # `lank kb ingest|search|list|delete|clear|eval` 命令（纯标准库）
│   ├── resilience.py        # ★ 熔断器 / 滑动窗口限流 / 配额异常（API 韧性）
│   ├── skills.py            # ★ Skill 式流程（SKILL.md 解析/索引/渐进加载）
│   ├── skill_cli.py         # `lank skill list|show` 命令（纯标准库）
│   ├── web_server.py        # ★ 学习网页后端（纯标准库 HTTP + JSON API + 实验任务隔离）
│   ├── course.py            # ★ 项目搭建路线数据层（项目骨架/步骤详情）+ 项目态代码练习执行器与项目导出
│   ├── agent/               # ★ ReAct 框架层
│   │   ├── types.py         # 数据模型（Plan/Step/ReviewVerdict）
│   │   ├── prompts.py       # PLAN/EXEC/REVIEW 三段提示词
│   │   ├── planner.py       # 分类 + 规划
│   │   ├── executor.py      # 按步骤执行（每步紧凑上下文）
│   │   ├── reviewer.py      # 验收审核
│   │   ├── loop.py          # AgentLoop 状态机
│   │   ├── toolset.py       # 各阶段工具集裁剪（省 token / 防越权）
│   │   ├── trace.py         # 可观测 trace（run 事件流落盘 / 汇总 / 格式化）
│   │   ├── interaction.py   # 可插拔 HITL 交互层（Callback / Auto / Queued）
│   │   ├── budget.py        # 任务级预算与超时（RunBudget）
│   │   ├── checkpoint.py    # 任务状态持久化（断点恢复用）
│   │   ├── untrusted.py     # 外部内容不可信标记（注入防护）
│   │   └── context.py       # 工具与循环的通信上下文
│   ├── memory/              # ★ 记忆子系统（原 memory.py 升级）
│   │   ├── __init__.py      # 对外 API（兼容旧调用）
│   │   ├── store.py         # 持久化（会话/摘要/事实/画像/程序性流程）
│   │   ├── summarizer.py    # 会话总结器（结束总结 + 长会话增量）
│   │   ├── extractor.py     # 画像抽取器
│   │   ├── retriever.py     # 关键词加权检索（可选叠加向量增强）
│   │   ├── vector.py        # ★ 可选本地向量后端（fastembed，未装自动降级）
│   │   └── forget.py        # 遗忘清理
│   └── tools/               # 工具模块（29 个内置工具）
│       ├── __init__.py      # 工具注册/调度/校验/截断/白名单/容错重试/结构化结果
│       ├── errors.py        # 工具层异常与结构化错误（ToolErrorInfo/ToolError/超时/沙箱）
│       ├── file_ops.py      # 文件操作（6 个工具，工作区沙箱）
│       ├── cmd_exec.py      # 命令执行（安全版：黑名单/截断）
│       ├── system.py        # 系统工具（3 个工具）
│       ├── todo_tools.py    # 待办管理（4 个工具）
│       ├── plan_tools.py    # ★ 规划工具（submit_plan/step_done/ask_user 等）
│       ├── memory_tools.py  # ★ 记忆工具（memory_search/remember 等）
│       ├── kb_tools.py      # ★ 知识库工具（kb_ingest/kb_search/kb_list）
│       ├── subagent_tools.py # ★ 子智能体委派（独立上下文，只回传摘要）
│       └── skill_tools.py   # ★ 技能工具（load_skill/list_skills）
├── evals/
│   └── smoke.json           # ★ 默认冒烟评测集（任务 + 断言）
├── web/                     # ★ 学习网页前端（无构建：index.html / styles.css / app.js / diagrams.js；风格对齐 lankhub，见 web/README.md）
├── content/                 # ★ 学习内容数据（course/ 从零搭建 mini-lank：5 阶段 15 步 + 项目骨架 + 讲义 + 概念卡/题库/求职指南/资料索引）
├── docs/
│   ├── design.md            # ★ ReAct 框架 + 记忆系统设计文档
│   ├── learning-roadmap.md  # ★ 学习化与网页化路线
│   └── gap-analysis.md      # ★ 能力与知识点缺口分析 + 进展记录
├── README.md
├── pyproject.toml
├── requirements.txt
├── lank.cmd
└── todo.md
```

---

## 🏗️ 系统架构

### 分层架构图

```
┌─────────────────────────────────────────────────┐
│                   CLI 入口层                      │
│  lank tui  │  lank ai  │  lank set  │  lank ... │
│           __main__.py  →  cli.py                │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────┴──────────────────────────┐
│                 Agent 框架层 (agent/)             │
│   ┌──────────┐  ┌──────────┐  ┌──────────────┐  │
│   │ Planner  │  │ Executor │  │  Reviewer    │  │
│   │(分类+规划)│  │(逐步执行) │  │ (验收审核)   │  │
│   └────┬─────┘  └────┬─────┘  └──────┬───────┘  │
│        └─────────────┴───────────────┘          │
│              AgentLoop (状态机)                  │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────┴──────────────────────────┐
│                   核心业务层                       │
│  ┌──────────┐  ┌──────────────┐  ┌───────────┐  │
│  │ AIClient │  │ Memory (包)  │  │  Config   │  │
│  │(API+重试) │  │ 四层记忆     │  │(~/.lank/) │  │
│  └────┬─────┘  └──────┬───────┘  └─────┬─────┘  │
│  ┌────┴────────────────┴───────────────┴─────┐  │
│  │         model_config (模型参数)            │  │
│  └───────────────────────────────────────────┘  │
│  ┌──────────┐  ┌──────────────────────────────┐  │
│  │   TUI    │  │           utils              │  │
│  │ (聊天UI) │  │ (主题/统计/导出/原子写)       │  │
│  └──────────┘  └──────────────────────────────┘  │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────┴──────────────────────────┐
│                  工具系统 (Tools)                 │
│  ┌──────────────────────────────────────────┐   │
│  │        tools/__init__.py (v2)            │   │
│  │   注册表 + 校验 + 截断 + 白名单            │   │
│  │   category / danger_level / approval     │   │
│  └──────────────────────────────────────────┘   │
│  ┌───────┐┌───────┐┌──────┐┌──────┐┌────────┐  │
│  │file_ops│cmd_exec│system│ todo │plan_tools│  │
│  │  6    │ 1(安全) │  3   │  4   │   5     │  │
│  └───────┘└───────┘└──────┘└──────┘└────────┘  │
│  ┌──────────────┐                               │
│  │ memory_tools │ 4 个记忆工具                   │
│  └──────────────┘                               │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────┴──────────────────────────┐
│               外部依赖 & 持久化                    │
│  DeepSeek API  │  ~/.lank/config.json           │
│  OpenAI SDK    │  ~/.lank/memory/               │
│  Rich / prompt_toolkit  │  ~/.lank/todos.json   │
│  ~/.lank/logs/ │  ~/.lank/allowlist.json        │
└─────────────────────────────────────────────────┘
```

### 一次 AI 对话的完整路径（ReAct）

以 `lank ai "帮我搭建一个 Python 项目脚手架"` 为例：

```
用户输入（复杂业务）
  │
  ├─ cli.py:run_ai_chat → AgentLoop.run(input, memory_text)
  │    ├─ get_relevant_context(input)   ← 「提前的加载」：检索相关记忆
  │    │
  │    ├─ [1] Planner.plan_or_answer()  ← 一次流式请求
  │    │     ├─ PLAN_PROMPT + 记忆 + 工具描述
  │    │     ├─ 简单问答 → 直接流式回答（不进框架）
  │    │     └─ 复杂任务 → 模型调用 submit_plan → Plan（步骤+验收标准）
  │    │
  │    ├─ [2] 计划确认（on_plan_render + on_plan_confirm）
  │    │     └─ 用户确认 / /auto 自动通过
  │    │
  │    ├─ [3] Executor.execute_plan()   ← 每步独立紧凑上下文
  │    │     ├─ EXEC_PROMPT（目标+当前步+前步摘要）
  │    │     ├─ 工具循环（确认/白名单）→ 步骤完成调 step_done
  │    │     └─ 步骤结果摘要 → 下一步
  │    │
  │    └─ [4] Reviewer.review()  ← 可迭代
  │          ├─ REVIEW_PROMPT（对照验收标准逐条核对）
  │          ├─ 可交付 → 总结交付（用户终审）
  │          └─ 未达标 → 追加 new_steps → 回到 [3]（最多 N 轮）
  │
  └─ 退出：finalize_session（会话摘要）+ extract_and_update_profile（画像抽取）
```

### 模块依赖关系

```
__main__ ──→ cli ──→ config ──→ model_config
            │  │
            │  ├──→ tui ──→ config, memory
            │  │
            │  ├──(lazy)──→ agent ──→ planner/executor/reviewer/loop
            │  │              │
            │  │              └──→ ai_client ──→ config, model_config, tools
            │  │
            │  ├──→ memory ──→ config, utils(原子写)
            │  │
            │  └──(lazy)──→ utils ──→ config

tools/__init__ ──→ file_ops / cmd_exec / system / todo_tools
               ├─→ plan_tools ──→ agent.context（与运行中的 AgentLoop 通信）
               └─→ memory_tools ──→ memory（检索/写入）
```

> **注意:** `ai_client` 和 `utils` 使用懒加载（try/except ImportError），确保在未安装 `openai` 时 `lank tui` 仍可正常运行。工具模块与 `tools/__init__.py` 之间存在有意的循环导入——子模块导入 `register_tool`，而 `__init__.py` 在底部导入子模块以触发工具注册。`plan_tools`/`memory_tools` 通过 `agent.context` 与运行中的 `AgentLoop` 通信，避免直接循环依赖。

---

## 🎓 学习方法（本项目为学习项目）

LANK 是一个**学习项目**——目标是亲手实现一个带 ReAct 框架、记忆系统、全屏终端界面的 AI 助手，深入理解 AI Agent 的工程实现。设计文档 [`docs/design.md`](docs/design.md) 记录了完整的设计与决策过程（先讨论方案、再写代码）。

> 📚 **学习化与网页化路线**：参考了程序员鱼皮（编程导航 / 面试鸭 / 鱼皮 AI 导航）与 Datawhale Hello-Agents、Hugging Face、Microsoft 等公开资料，整理了「八股知识地图 × lank 代码对照」与分阶段路线（可观测 trace → 学习内容库 → 交互式网页），见 [`docs/learning-roadmap.md`](docs/learning-roadmap.md)。
>
> 🔍 **能力缺口清单**：对照外部学习路线与八股考点的「lank 能力/知识点缺口分析」见 [`docs/gap-analysis.md`](docs/gap-analysis.md)。
>
> 🗂️ **学习内容数据**（网页直接读取）：[`content/`](content/README.md) —— `sources.json`（资料索引）、`concepts/*.md`（11 张概念卡）、`quiz/*.json`（6 组 59 道八股自测题）、`career/interview-guide.md`（求职指南，字段契约见 `content/README.md`）。
>
> 🌐 **项目搭建式学习网页**：`lank web` 本地启动（默认 `http://127.0.0.1:8765/`）——从零搭建 mini-lank（5 阶段 15 步、14 个代码模块、80 条隐藏断言：施工说明 / 结构可视化 / 补全代码过隐藏测试 / 导出可运行项目），并保留概念卡、题库、轨迹、记忆解释、评测报告与求职指南。

### 这个项目能学到什么

| 主题 | 对应代码 | 核心知识点 |
|------|---------|-----------|
| ReAct Agent 框架 | `lank/agent/` | Plan→Act→Review 状态机、验收标准前置、每步紧凑上下文、迭代控制 |
| 工具调用（function calling） | `lank/ai_client.py` + `lank/tools/` | OpenAI 工具循环、流式解析、工具注册表模式 |
| 记忆系统 | `lank/memory/` | 四层记忆、会话总结、画像抽取、关键词加权检索、遗忘策略 |
| 全屏终端 UI | `lank/tui.py` | prompt_toolkit 全屏应用、输入框固定底部、滚动锚点、线程桥接 |
| 安全防护 | `lank/tools/cmd_exec.py` + `__init__.py` | 命令黑名单、白名单、确认门（fail-closed）、路径穿越 |
| 工程实践 | 全部 | 配置缓存、原子写、日志、单元测试、多 agent 代码审查 |

### 建议的学习路径

1. **先读设计文档** `docs/design.md`——理解 ReAct 框架与记忆系统的设计意图、关键决策（分类/规划合并、验收标准前置、检索评分等）
2. **按下方「代码阅读路线」读源码**——入口 `__main__.py` → `cli.py` → `agent/loop.py` 三步走
3. **对照 git 提交历史学习演进**——每个 commit 对应一个功能或修复，看一个功能如何从无到有、又如何被审查修复（commit message 都写明了原因）
4. **动手改**：照 `tools/plan_tools.py` 模板添加一个新工具、改 `agent/prompts.py` 提示词观察行为变化、给记忆检索换一种算法
5. **跑测试**：`python -m unittest discover -s tests`——136 个冒烟测试离线可验证（零 API 依赖，含脚手架 / 失败提示检查），改代码后先跑测试再验证
6. **开学习网页**：`lank web` 从「搭建路线」开始，照着项目蓝图用 15 步搭一个 mini-lank（读施工说明 → 看位置图 → 补全代码过隐藏测试 → 导出 zip 跑通 `python run.py --demo`），再去资料库/实验室/求职指南查漏补缺

### 实际踩过的几个坑（都值得研究）

- **定制提示词从未传给模型**：`chat()` 没透传 `system_prompt` 时，planner/executor 的提示词是死代码——调试 AI 行为前，先确认提示词真的到达了模型
- **测试全绿但功能是假的**：reviewer 用了不执行工具的 `complete()`，`submit_review` 从未执行，测试 mock 恰好掩盖了真实行为——mock 要贴近真实调用链
- **prompt_toolkit 滚动**：必须用 cursor 锚定机制，且行数计算要和渲染层用同一套算法（`split_lines`），自己推算行数必然对不上
- **确认门 fail-open**：无回调时危险工具静默执行——安全默认必须 fail-closed，而不是"有回调才询问"
- **全屏 UI 的日志**：后台线程的 warning 直接写 stderr 会打花备用屏幕，全屏期间要静默终端日志；但静默只能针对 stderr handler——`FileHandler`/`RotatingFileHandler` 也是 `StreamHandler` 子类，用 isinstance 匹配会误伤日志文件
- **可配置模板用 str.format()**：用户自定义提示词里写代码/JSON 示例（含字面 `{ }`）直接抛 KeyError 炸掉整个任务——对可被外部覆盖的模板只能替换已知占位符
- **流式响应拿不到 token 用量**：不传 `stream_options={"include_usage": True}` 时流式 chunk 全不带 usage，token 统计永远为 0——/stats 与实际成本不可观测
- **后台线程持有可变状态**：把 live 列表直接交给守护线程，线程生命周期长于提交方法时，下一轮 append 与迭代并发产生数据竞争——传快照，不传引用
- **无上限增长的集合**：进程内"防重登记"类 set 随运行时长无限撑大——用有界 LRU（OrderedDict + 淘汰最旧）封住

---

## 📖 代码阅读路线

如果你是第一次阅读这个项目的源码，以下是推荐的阅读顺序。

### 推荐阅读顺序

| 顺序 | 文件 | 关注点 | 预计 |
|:----:|------|--------|:----:|
| 1 | `lank/__init__.py` → `__main__.py` | 项目入口，了解启动方式 | 1 min |
| 2 | `lank/cli.py` | CLI 命令路由 + AI 聊天主循环（ReAct 接入点） | 10 min |
| 3 | `lank/model_config.py` | 模型定义、参数、提示词组装，纯配置+工具函数，无外部依赖 | 3 min |
| 4 | `lank/config.py` | 配置持久化（带缓存）、环境变量覆盖、交互式配置向导 | 5 min |
| 5 | `lank/tools/__init__.py` | **工具注册表模式**，`register → get_all → execute`，v2 元数据/校验/白名单 | 5 min |
| 6 | `lank/agent/types.py` → `loop.py` | **ReAct 框架核心**：数据模型 + 状态机（plan→act→review） | 10 min |
| 7 | `lank/agent/planner.py` → `executor.py` → `reviewer.py` | 三个阶段实现，理解紧凑上下文与验收标准 | 10 min |
| 8 | `lank/memory/` | 四层记忆：store/summarizer/extractor/retriever/forget | 10 min |
| 9 | `lank/ai_client.py` | 底层 API：流式解析 + 工具循环 + 退避重试 | 10 min |
| 10 | `lank/tui.py` / `utils.py` | UI 入口与工具集 | 可选 |

### 三条阅读路径

- 🟢 **快速路径**（理解骨架）：`1 → 2 → 3 → 5`，了解入口 → 路由 → 模型配置 → 工具注册即可把握全局
- 🟡 **标准路径**（理解全貌）：按顺序 `1 → 8` 全部阅读，覆盖所有核心模块
- 🔴 **扩展路径**（想添加功能）：
  - 添加新工具 → 重点读 `5 → 6`（工具注册 + 一个工具模块当模板）
  - 修改 Agent 流程 → 重点读 `6 → 7`（AgentLoop + 三个阶段）
  - 添加新模型 → 重点读 `3 → 4`（模型配置 + 配置管理）
  - 修改记忆逻辑 → 重点读 `8`（memory/ 包）

### 关键设计模式

整个项目围绕几个核心模式构建，理解它们是读懂代码的关键：

**1. 工具注册表** (`tools/__init__.py`)

添加新工具只需两步：写一个函数 + 调一行 `register_tool()`。AI 客户端完全不感知具体工具——它只通过 `get_all_tools()` 获取 OpenAI 格式的 schema，通过 `execute_tool()` 调度执行。

```python
# 添加新工具: tools/my_tool.py
from . import register_tool

def my_func(arg1: str) -> str:
    return f"处理结果: {arg1}"

register_tool(
    name="my_tool",
    description="我的自定义工具",
    func=my_func,
    parameters=[{"name": "arg1", "type": "string", "description": "参数1"}],
    requires_approval=False,  # True = 需要用户确认
)
```

**2. 配置优先级** (`config.py`)

```
环境变量 (OPENAI_API_KEY 等)  >  配置文件 (~/.lank/config.json)  >  默认值
```

`load_config()` 逐层合并，后覆盖前。`AIClient.__init__` 还有自动修复逻辑——如果用户把 API Key 填到了 `api_base` 字段，会自动检测并修正。

**3. 流式 + 工具循环混合** (`ai_client.py`)

这是一个巧妙的双模式设计：
- **首轮请求** 使用流式输出，`_accumulate_stream()` 实时回调每个 token 给 UI 渲染，同时从 chunk 中拼装 tool_calls。
- **工具调用循环** 切换到非流式，`_run_tool_loop()` 严格控制消息顺序：必须 `assistant(tool_calls)` → `tool(result)` → ...，循环最多 `MAX_TOOL_CALL_ROUNDS` 轮。

**4. 模型回退机制** (`model_config.py`)

`get_model(name)` 在 `MODELS` 字典中查找，找不到则返回 `FALLBACK_MODEL`。这意味着老的配置项（如之前的 `deepseek-chat`）不会报错，而是自动回退到 `deepseek-v4-flash`。

**5. ReAct 状态机** (`agent/loop.py`)

`AgentLoop` 是核心状态机：分类 → PLAN（拆解任务）→ ACT（每步紧凑上下文执行）→ REVIEW（对照验收标准）→ 未达标自动迭代。三个阶段通过 `planner`/`executor`/`reviewer` 实现，UI 层只提供回调（`AgentCallbacks`），框架与界面完全解耦。

**6. 工具-循环通信** (`agent/context.py`)

规划/执行/审核工具（`submit_plan`/`step_done`/`submit_review`）是模块级注册函数，通过 `agent.context` 的当前循环引用与运行中的 `AgentLoop` 通信，避免工具注册表与框架的循环依赖。

### 数据存储布局

所有持久化数据都在 `~/.lank/` 下，纯 JSON 文件，无需数据库（全部原子写入）：

```
~/.lank/
├── config.json          # 用户配置（API Key、模型、主题、ReAct/记忆参数等）
├── stats.json           # 使用统计（会话/消息/工具调用 + token 用量增量落盘）
├── todos.json           # 待办事项
├── allowlist.json       # 工具/命令白名单（确认时可永久放行）
├── logs/                # 日志（lank.log，滚动保留 3 份）
├── memory/
│   ├── history/         # 原始会话 (YYYYMMDD_HHMMSS_xxxx.json)
│   ├── summaries.json   # 情景记忆：会话摘要（LLM 生成）
│   ├── facts.json       # 语义记忆：事实/偏好（来源/重要性/提及次数）
│   ├── procedures.json  # 程序性记忆：可复用工作流/步骤模式
│   └── profile.json     # 用户画像（由 facts 聚合，兼容旧格式）
└── exports/             # 对话导出 (Markdown / JSON)
```

---

## 📄 许可证

本项目采用 MIT 许可证。

---

**享受你的私人 AI 终端助手吧！** 😄
