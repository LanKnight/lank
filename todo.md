# LANK 待办清单

## 框架结构 ReAct ✅ v0.3.0 已实现（docs/design.md 定稿）

- [x] 先拿到用户内容
    - [x] 简单问答内容，直接回答
    - [x] 复杂业务
        - [x] plan 模式：`agent/planner.py` 拆解任务为带验收标准的步骤计划，用户确认后执行（`/auto` 可全自动）
        - [x] act 模式：`agent/executor.py` 每步独立紧凑上下文，逐步调用工具完成任务
        - [x] review 模式：`agent/reviewer.py` 对照验收标准审核是否可交付
            - [x] 可交付 -> 直接总结交付（用户终审）
            - [x] 未达到预期 -> 制定新步骤（new_steps）自动迭代重跑（最多 max_review_rounds 轮）
- [x] 系统提示词完善：PLAN/EXEC/REVIEW 三段提示词（`agent/prompts.py`），支持 `plan_prompt`/`exec_prompt`/`review_prompt` 配置覆盖

## 后期

- [x] 记忆系统 v0.3.0 基础版：会话滚动摘要 + 自动画像抽取 + 关键词加权检索（`lank/memory/`）
- [x] 上下文压缩：工具/命令输出截断改首尾保留式 smart_truncate（保尾部结论）、记忆注入预算封顶（memory_max_inject_chars）、单步字符预算护栏（max_step_context_chars）、token 用量增量落盘（/stats 可观测）
- [x] 向量检索（`memory/vector.py`，fastembed 本地 ONNX、零网络 API）：默认关闭（memory_vector_enabled），未安装/失败静默降级关键词路径；DeepSeek 无 embedding API，故走本地后端
- [x] 程序性记忆（`procedures.json`）：任务成功后自动沉淀可复用工作流，规划阶段按相关性注入（memory_procedural_enabled / memory_procedure_top_k），/memory 可查看管理

## 已修复（v0.3.0）

- [x] 400 上下文爆炸：会话滑动窗口（max_history）+ 工具结果截断（tool_output_limit）+ 每步紧凑上下文
- [x] 调用工具的安全：命令执行危险命令黑名单 + 输出截断 + 白名单（allowlist.json）+ 参数化执行（非 Windows）
- [x] todo id 删除后重复、calculate 幂运算 DoS、会话文件秒级冲突、版本号硬编码
- [x] 配置读取缓存、JSON 原子写、日志系统、API 429/5xx 退避重试、工具参数校验
- [x] **输入框固定底部**：`lank tui` / `lank ai` 重写为 prompt_toolkit 全屏聊天界面，
      输入框钉在屏幕最底部、消息内容向上滚动堆积，`PageUp`/`PageDown` 回看历史，不再清屏闪烁
- [x] **流式 token 统计恒 0**：`_create_completion` 流式请求补 `stream_options={"include_usage": True}`（不传则流式 chunk 不带 usage，纯对话路径 /stats 失真）；兼容供应商不认此参数时自动降级重试
- [x] **终端日志开关误伤日志文件**：`set_console_logging` 原用 isinstance(StreamHandler) 匹配，连带命中 RotatingFileHandler → 改为只精准调整 stderr handler
- [x] **可配置提示词崩溃**：exec/review 模板原用 str.format() 渲染，用户自定义提示词含字面 `{ }`（代码/JSON 示例）即抛异常炸掉整个任务 → 改 `_render()` 只替换已知占位符
- [x] **TUI 总结线程数据竞争**：守护线程改收历史快照，不再持有 live `ai_history` 引用；防重登记集合改有界 LRU
- [x] **doctor 短 Key 脱敏**：`lank doctor` 对短 API Key 不再拼前后缀（几乎外泄全文），长 Key 只露首4末2

## Agent 框架 / token 效率优化

- [x] 按阶段裁剪工具 schema（`agent/toolset.py`）：PLAN 只给 submit_plan/ask_user、REVIEW 只给 submit_review、ACT 排除计划控制工具；各阶段提示词不再重复附 `get_tool_descriptions()`（每次请求省 2k~7k 字符）
- [x] 终结型工具（submit_plan/step_done/submit_review）执行成功即结束工具循环，不再多请求一轮收尾文本（每个计划/每一步各省一次 API 往返）
- [x] `ai_client` 首轮与循环内重复的工具执行逻辑合并为 `_execute_tool_calls`
- [x] 规划阶段历史按字符预算裁剪（`planner_history_chars`，默认 8000）
- [x] 分阶段 token 用量统计（AgentResult.usage，`lank run` 输出规划/执行/审核明细）
- [x] 修复未安装 prompt_toolkit 时 `lank/tui.py` 因 `Buffer` 注解在导入期 NameError 崩溃（`from __future__ import annotations`）；TUI 测试在缺依赖时跳过

## 后续计划

- [x] **P0-1 可观测 trace**（`agent/trace.py` + `runs_cli.py`）：run 事件流落盘 `~/.lank/runs/<run_id>.jsonl`（run/阶段/计划/步骤/工具/审核/用量与耗时）；`lank runs list|show [--json]` 回放；`AgentResult.run_id`；测试 62 通过
- [x] **P0-2 交互抽象（HITL 可插拔）**（`agent/interaction.py`）：`Interaction` 四决策点（计划确认/工具审批/提问/终审）；`CallbackInteraction` 兼容 TUI/runner；`AutoInteraction`；`QueuedInteraction` 排队等待外部回传（超时安全默认）；`confirm_tool` 注入 AIClient（不再共用 on_tool_call、fail-closed）；审批事件写 trace；测试 67 通过
- [x] **P0-3 `lank eval` 任务级评测**（`eval_runner.py` + `eval_cli.py` + `evals/smoke.json`）：独立工作区跑 AgentLoop；断言 file_exists/file_contains/file_not_contains/command；报告通过率/耗时/token + 与上次对比；历史 `~/.lank/evals/<suite>.jsonl`；`--json`/`--keep`/`--task`/`--model`；`working_dir_override` 进程内隔离工作区；测试 72 通过
- [x] **P1-1 上下文与记忆可解释性**：`llm_request` 事件（system/tools/messages 字符构成）、`tool_truncated` 事件、`memory_retrieve`/`memory_inject` 事件、`explain_retrieval` + `lank memory explain`（评分分量/入选明细/注入文本）；测试 79 通过
- [x] **P1-2 任务级预算与超时**：配置 `run_max_tokens` / `run_timeout_seconds`（0=不限）；`agent/budget.py` `RunBudget` + ContextVar 在每次 API 请求前拦截；阶段边界与步骤间检查；超限保留已完成步骤、写 `run_aborted` 事件、返回 `success=False` + 中止说明；`lank runs` 展示中止原因；测试 83 通过
- [x] **P1-3 断点恢复**：`agent/checkpoint.py` 状态落盘 `~/.lank/runs/<run_id>.state.json`；运行中每步/审核后持久化；预算中止保存 `paused`；`AgentLoop.resume(run_id)` 新 run 接续（跳过规划/确认、只跑 PENDING 步骤）；旧 run 标记 `resumed`+`resumed_by`；`lank runs` 标 `[可恢复]`/`[已接续->id]`；`lank resume <run_id> [--cwd DIR]`；trace 写 `plan_resumed`；测试 86 通过
- [x] **P1-4 工作区沙箱与注入标记**：`tools/errors.py` + `file_ops._resolve_path` 默认拒绝工作区外路径（`..`/绝对路径/符号链接逃逸，`workspace_sandbox` 默认 true、`workspace_allow_outside` 例外）；拒绝写 trace `sandbox_denied`；`agent/untrusted.py` 给外部工具结果包裹 `<untrusted_tool_output>`（转义伪造闭合标签、控制类工具 `untrusted_output=False`、`untrusted_output_markers` 可关）并在三段提示词+默认系统提示词加安全声明；测试 92 通过
- [x] **P1-5 MCP 客户端**：`mcp_client.py` stdio JSON-RPC 2.0（initialize/initialized、tools/list 分页、tools/call 超时、子进程清理）；`mcp_servers` 配置加载与失败隔离；工具注册为 `mcp__<server>__<tool>`（category=mcp、approval=confirm、untrusted_output=True、metadata 来源、JSON Schema→参数映射），仅 ACT 阶段可用；`mcp_cli.py` 提供 `lank mcp list|tools [--json]`；CLI 在 tui/ai/run/resume/eval 启动时自动加载；`tests/fake_mcp_server.py` 离线测试 97 通过
- [x] **P2-1 最小 RAG 知识库**：`kb.py` 段落优先切块（滑窗/overlap/元数据）+ 持久化 `~/.lank/kb/index.json`（原子写+锁）+ 关键词/短语打分（中文 2-gram，`explain` 分量，可选本地向量）；`kb_ingest`/`kb_search`/`kb_list` 工具（ACT；ingest 走工作区沙箱并需确认；search 结果不可信标记）；`lank kb ingest|search|list|delete|clear --yes`；trace `kb_ingest`/`kb_retrieve`；测试 106 通过
- [x] **P2-2 API 工程（模型层）**：`extract_usage` 解析 OpenAI/DeepSeek 缓存命中字段并落盘 `/stats`；`AIClient.total_cached_tokens` + 命中率摘要；`structured_complete`（json_schema→json_object→none 自动降级、代码块去围栏、轻量 Schema 校验、`structured_output_degraded` trace）；`fallback_models` 备用模型降级路由（`model_fallback` trace、粘性切换、401 不降级）
- [x] **P2-3 工具级容错元数据与结构化错误**：`register_tool` 新增 `timeout/retryable/readonly/idempotent`（只读默认幂等；内置只读/幂等标注；MCP annotations 映射）；`execute_tool_result()` 返回 `ToolExecutionResult` + `ToolErrorInfo(code/message/hint/retryable)`，`execute_tool()` 兼容 `(bool,str)`；错误码 unknown/invalid_arguments/sandbox_denied/timeout/execution_error（MCP 分类）；timeout 元数据守护线程等待；仅只读或幂等且 retryable 工具按 `tool_max_retries=1` 自动重试并写 trace `tool_retry`，`tool_result` 记 `error_code/attempts`；失败结果不包不可信标记；测试 112 通过
- [x] **P2-4 Subagent 与 Skill 式流程**：`subagent` 工具（独立上下文只传 task、仅回传摘要+统计、工具集排除递归/计划/提问、父 Interaction 审批、`subagent_max_depth` 深度护栏、`subagent_result_max_chars` 摘要上限、trace `subagent_start/end`）；`skills.py`（`~/.lank/skills/<名>/SKILL.md` frontmatter 解析、路径安全校验、索引注入 PLAN/EXEC/SUBAGENT/默认系统提示词、`load_skill`/`list_skills` 渐进加载、`lank skill list|show`、trace `skill_load`）；配置 `subagent_*`/`skill*`；测试 117 通过
- [x] **P2-5 RAG 自动评测 / 韧性限流 / 幂等缓存 / Skill 引用**：`kb_eval.py`（Hit@k/Recall/MRR/NDCG@k/关键词覆盖/拒答准确率 + thresholds 阈值 + 失败用例归因）+ `lank kb eval <dataset.json> [--top-k] [--json]`；`resilience.py`（三态 `CircuitBreaker`、滑动窗口 `RateLimiter`、`QuotaExceeded`）+ AIClient 接入（`circuit_breaker_threshold/cooldown`、`api_rate_limit_rpm`、`api_daily_token_quota`、`utils.get_today_tokens`，拦截写 trace `api_blocked`）；幂等写工具结果缓存（`tool_idempotency_enabled/ttl/cache_max`，key=工具+工作目录+参数哈希，`ToolExecutionResult.cached` + trace `tool_idempotent_hit`）；`skills.py` 附带引用文件二级按需加载（`load_skill(name, reference=...)`、`references` 清单、路径/符号链接防护、`lank skill show --reference`）；测试 125 通过
- [x] **P2 全部完成**（工具容错元数据 / RAG + 评测 / API 工程 + 韧性 / Subagent / Skill）
- [x] **求职向内容**：新增概念卡 `content/concepts/frameworks.md`（手写 vs LangGraph / CrewAI / AutoGen / OpenAI Agents SDK / 低代码平台、工程要素核对、面试答法）、题库分组 `content/quiz/06-career-interview.json`（`qfw-001~005`）、求职指南 `content/career/interview-guide.md`（简历要点、60 秒介绍、12 个高频追问、模拟面试流程、自检清单）；内容共 11 卡 / 6 组 / 59 题
- [x] **交互式学习网页（`lank web`）**：`lank/web_server.py`（纯标准库 HTTP + JSON API：总览/概念卡/题库/资料/求职指南/源码片段/轨迹列表与详情/发起实验任务/记忆解释/评测报告）+ `web/`（`index.html`/`styles.css`/`app.js`，无构建）；`__main__.py` 优先拦截 `web` 子命令（缺 rich 也能启动）；`AgentLoop.run(run_id=...)` 支持预生成 id 轮询；风险控制：仅监听 127.0.0.1、路径边界校验、网页任务隔离在 `~/.lank/web_workspaces/<run_id>`、同时只允许一个任务；测试 `TestWeb` 6 例，总计 131 通过
- [x] **网页视觉对齐 lankhub**：参考 `D:\aboutWork\assignment\lankhub`（只读，未改动）的纸墨/水墨设计语言——纯白纸底、墨色宋体、细灰描边卡片、墨色主按钮、圆角标签、深墨代码块、朱红印章、sticky 顶栏与页脚；重写 `web/styles.css`、`web/index.html`，`app.js` 适配顶栏/页脚与居中排版；新增 `web/README.md` 记录设计变量、视图/接口与合并到 Next.js 16 + React 19 + Tailwind 4 的映射（本地仍保持零构建 stdlib 运行）
- [x] **闯关式学习路线重做（按反馈）**：把收集的学习资料、源码与 59 道八股整理成 `content/course/`（`curriculum.json` 6 章 14 关、`lessons/` 14 份讲义、`exercises.json` 9 个 Python 代码实战）；新增 `lank/course.py`（课程完整性校验、关卡详情、子进程隐藏测试执行器：默认 6s 超时、危险调用黑名单、逐条断言结果、参考实现）；新增 `web/diagrams.js` 14 个交互式结构图（步骤高亮 + 播放流程）；`lank web` 首页改为**闯关地图**（XP/段位/进度、锁定/可挑战/已通关、预览全部/重置）+ **关卡页**（目标/讲义、可视化、八股试炼、代码编辑器+运行测试+提示/参考实现、通关条件侧栏与完成解锁）；原概念卡/题库/轨迹/记忆/评测/求职保留为资料库与实验室；测试新增 `TestCourse` 3 例 + `TestWeb` 课程端点 1 例，共 135 通过
- [x] **按反馈重做学习路线为「从零搭建 mini-lank」项目实战**：去掉 XP/段位/闯关关卡，改成 5 阶段 15 步（14 个代码模块 + 1 步收尾）；`content/course/project/` 提供 mini-lank 骨架（run.py、llm.py MockLLM、prompts.py、tools/errors.py 等），`curriculum.json` 5 阶段 15 步 + 项目蓝图树，15 份施工讲义，`exercises.json` 14 个模块练习（starter/完整参考实现/80 条隐藏断言：config、types、context、tool registry、builtin+sandbox、memory、RAG、trace、budget、checkpoint、resilience、agent loop、cli 装配、eval）；`lank/course.py` 改为项目态执行器（骨架 + 参考实现 + 已完成步骤的用户草稿 + 本次代码 → 临时项目子进程导入测试）、新增 `export_project`（zip + PROGRESS.md）、新策略（允许文件读写、拦截进程/网络/动态执行/危险系统调用、10s 超时）；`web_server.py` 新增 `/api/course/steps/<id>`、`/api/course/scaffold`、`POST /api/project/export`，`/api/code/run` 支持 `files`；前端首页改为项目进度 + 项目蓝图树 + 阶段步骤列表（无 XP/段位），步骤页为施工说明 + 位置图 + 代码补全 + 折叠八股，支持草稿联动测试、完成解锁、下载项目 zip；`diagrams.js` 新增 `project-skeleton`、`trace-flow`（共 16 图）；测试更新 `TestCourse` 4 例 + `TestWeb` 课程与导出端点 1 例，共 136 tests OK（11 skipped）；CDP 实测 14 个代码步骤全部「填参考实现 → 测试通过 → 完成 → 解锁下一步」、收尾步骤 2 图渲染、首页 15/15 且 14 个模块标为「你已写」；导出的 zip 解压后可独立 `python run.py --demo` 写出 `notes/result.txt`
- [x] **代码编辑器升级为 VS Code 风格**：步骤页代码区重做为深色 IDE（标题栏 + 文件标签/脏标记 + 面包屑 + 活动栏 + 资源管理器项目树 + 行号/当前行 + Python 语法高亮 + minimap canvas + 蓝色状态栏行列坐标 + 运行/重置/参考实现按钮）；透明 textarea 叠加高亮层（`wrap=off`，滚动/字号/行高严格同步）；纯 JS 词法高亮（Dark+ 配色，支持三引号多行串/注释/装饰器/函数与类名），新增 Tab 多行缩进、Enter 自动缩进、Ctrl+/ 注释切换、Ctrl+S 草稿提示、minimap 点击跳转、资源管理器折叠与骨架文件只读查看；CDP 实测高亮/行号/缩略图/快捷键/运行测试/预览长代码均正常
- [x] **代码编辑器增强：全屏 + 参考实现并排**：标签栏新增「全屏」按钮（编辑器挂到 body 铺满视口、Esc 退出、切路由自动清理；全屏时测试结果面板收进 IDE 底部、状态栏上方并适配深色终端风格，退出后归位）；「参考实现」从下方改为编辑区右侧只读并排面板（标题/文件名/关闭、行号 + 同套 Python 高亮、打开时隐藏 minimap、窄屏浮层，按钮文案切换「参考实现 / 收起参考」）；CDP 实测右侧并排尺寸、全屏几何 1440×1100、全屏内失败/通过结果面板、Esc 归位与参考面板保持
- [x] **降低难度、把教学做简洁清晰（按反馈）**：15 份讲义重写为短结构（做什么 / 在框架里的位置 / 规则速查 / 一步步写含关键代码片段 / 小例子 / 易错点 / 一句话记住），去重页面一级标题与重复铺垫，篇幅约减半；14 个 starter 改为编号分步 TODO 脚手架（第 1 步已给出、其余注明做什么，保留 `NotImplementedError`）；80 条隐藏测试全部加中文「怎么改」hint，harness 回传、前端在未通过测试行下方显示（通过不显示）；14 个题面精简；测试新增脚手架与失败提示断言；CDP 实测第 1 关错误实现 5 条失败均带提示、参考实现 5/5 通过后提示清空；136 tests OK（11 skipped）
- [ ] 下一步（用户主导）：本地审核「从零搭建 mini-lank」路线体验与文案 → 自行合并学习模块到 `D://aboutWork//assignment//lankhub`（本仓库不触碰 lankhub）；可选：把 14 个模块的讲义再拆细（每步多个小练习）、真实 API 跑 `lank eval` 记录数据、LLM-as-judge 评测、Streamable HTTP MCP

