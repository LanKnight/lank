# LANK 学习化与网页化路线图

> 定位：lank 不只是一个私人终端助手，更是一个"能亲手跑起来"的 Agent 教材。
> 近期继续补功能，中期做成可交互的学习网页；每个功能都对应一个可讲的 Agent 考点。

## 0. 对齐结论（2026-12-18 细化）

- **网页形态**：以 lank 为教具的**交互式教学/实验页**——带学习者操作和拆解 lank 的模块（改提示词/工具/记忆、看执行轨迹、做实验），不要求学习者从零重写一个 Agent。
- **成果去向**：网页不会另起炉灶，而是在已有站点 `D:\aboutWork\assignment\lankhub`（Next.js 16 + React 19 + Prisma 7 + SQLite + Auth.js）上**新增学习模块**；本仓库只做 lank 本体优化 + 教学内容数据沉淀，**当前不修改 lankhub 的任何代码**（只读调研记录见 `docs/gap-analysis.md` 第 3 节）。
- **数据先行**：已查阅资料与八股结构化保存到 `content/`（`sources.json`、`concepts/*.md`、`quiz/*.json`、`career/interview-guide.md`，当前共 14 个来源、11 张概念卡、6 组 59 题），字段契约见 `content/README.md`，网页直接读取。
- **当前进展（2026-12-19 更新）**：缺口清单 P0/P1/P2 已全部落地；**学习网页按二次反馈重做为「从零搭建 mini-lank」项目搭建路线**（`lank web`：先看项目蓝图与骨架，再按 5 阶段 15 步逐块补全 14 个代码模块并通过 80 条隐藏断言，收尾导出可运行 zip；无 XP/段位/闯关，项目进度与代码草稿本机保存；`lank/course.py` 项目态测试执行器 + `lank/web_server.py` + `web/` 纯标准库零构建；视觉沿用对齐 lankhub 的纸白/墨色宋体/细灰描边/深墨代码块/朱红印章，详见 `web/README.md`），先在本地审核测试体验，后续由你自行合并到 lankhub 学习模块。阶段 A/B/C 的内容已可在 `lank web` 体验；上文「对齐结论」中 2026-12-18 的闯关形态描述已被本次「跟着框架搭项目」路线取代，下文第 4 节阶段 C 的「FastAPI/SSE」为最初设想，实际落地为「Python 标准库 HTTP 服务 + 轮询/后续可换 SSE」。
- 下文第 4 节中「阶段 C 网页 MVP」的执行载体据此调整为 **lankhub 的学习模块**；阶段 A、B 仍在本仓库完成。

## 1. 总体思路

```
阶段 A（功能/地基）  可观测性 trace + 交互抽象 + 评测
        ↓            ← 让每次任务可回放、可度量，网页化直接复用
阶段 B（学习闭环）   概念卡片 + 八股题库 + 代码对照 + lank learn
        ↓            ← 先在终端里把"学"跑通
阶段 C（网页 MVP）   FastAPI + SSE + 交互式前端（轨迹/记忆/学习中心）
        ↓
阶段 D（进阶能力）   MCP、评测实验室、提示词/工具实验室
```

原则：

1. **项目即教材**：文档/题库里的每个知识点都能指向 lank 里的具体文件和行，而不是空谈概念。
2. **事件驱动**：CLI / TUI / Web 共用同一条 Agent 事件流，不各写一套。网页只是事件的另一种渲染。
3. **先本机后云端**：先做本机可运行的单页应用 + 本地数据（`~/.lank/`），再考虑部署与账号。

## 2. 外部参考资料（2026-12 检索）

| 资源 | 地址 | 适合用来做什么 |
|------|------|----------------|
| 程序员鱼皮 - 编程导航 | https://www.codefather.cn/ | AI 大模型应用开发 / AI Agent 应用开发学习路线、项目教程、面经与项目面试题解 |
| 程序员鱼皮 - 面试鸭 | https://www.mianshiya.com/ | 八股刷题与 AI 模拟面试，题库覆盖 AI 大模型、RAG、Agent 等方向 |
| 程序员鱼皮 - 鱼皮 AI 导航 | https://ai.codefather.cn/ | 免费 AI 教程、AI 编程工具教程；站内有 AI 大模型应用开发学习路线文章（如 `/post/2122900911138336769`），大纲见下文知识点核对 |
| Datawhale Hello-Agents | https://github.com/datawhalechina/hello-agents | 中文开源教材：Agent 原理 → 经典范式 → RAG/记忆 → Multi-Agent/MCP → 完整项目 |
| Microsoft AI Agents for Beginners | https://github.com/microsoft/ai-agents-for-beginners | 15 课左右，文字 + 视频 + 代码，覆盖工具、记忆、规划、RAG、多 Agent、部署 |
| Hugging Face AI Agents Course | https://huggingface.co/learn/agents-course | 免费英文课：Agent Loop、smolagents、LlamaIndex、LangGraph、Agentic RAG、Eval |
| DeepLearning.AI - Agentic AI | https://www.deeplearning.ai/courses/agentic-ai/ | 从零实现 reflection、tool use、planning、multi-agent、评估 |
| LangChain Academy | https://academy.langchain.com/ | Introduction to LangChain / LangGraph、Deep Agents 等免费课程（偏框架实践） |
| awesome-agentic-ai-zh 课程地图 | https://github.com/ljwl/awesome-agentic-ai-zh | 汇总对比多门 Agent 课程，便于挑一条主线 |
| Anthropic - Building Effective Agents | 官方研究文章（搜索同名标题即可） | 工作流 vs Agent、常见 Agent 设计模式，八股高频引用 |

从鱼皮 AI 导航那篇学习路线大纲里，可直接吸收为 lank 后续功能与考点的主题包括：

- Agent 核心原理：Agent 循环（ReAct 范式）、Workflow 与 Agent 的区别、任务拆解、规划（Plan-and-Execute）、反思与自我修正、终止条件与死循环防护、记忆（短期/长期）、Human-in-the-Loop
- 工具设计：工具描述怎么写、工具粒度、结果裁剪控制 token、工具很多时如何选对（分组/按需检索/动态加载）、调用容错（参数校验/超时/重试/幂等/熔断降级）
- 协议与标准：MCP（Host/Client/Server、Tools/Resources/Prompts、stdio 与 Streamable HTTP）、Agent Skills、A2A、AGENTS.md
- 多智能体：Sub-Agent、Handoff、适用场景与代价
- 框架：LangChain 与 LangGraph（StateGraph、Checkpointer、interrupt）、Spring AI、OpenAI Agents SDK 等，以及"什么时候不用框架"
- 运行时与 Harness：Agent Loop / Runtime / Harness 分层、长任务断点恢复、代码沙箱
- 可观测与评测：trace、token 成本、任务完成率、工具调用准确率

## 3. 八股知识地图 × lank 代码对照

下表既是学习清单，也是后续网页"学习中心"的目录。每一行：考点 → 现有代码 → 仍可补强的点。

| 主题 | 面试常见考点 | lank 现有对应 | 可补强 |
|------|--------------|---------------|--------|
| Agent 基础架构 | Agent = 大脑(LLM) + 记忆 + 规划(循环) + 工具；Workflow 与 Agent 的边界；何时不该用 Agent | `agent/loop.py`、`agent/prompts.py`、`README.md` 架构图 | 概念卡片、设计取舍说明 |
| ReAct 与规划 | Thought-Action-Observation；Plan-and-Execute；ReAct 易局部贪心/死循环；先规划后执行的代价；验收标准前置 | `planner.py`、`executor.py`、`reviewer.py`、`types.py` | 显式反思/条件触发重试；更细的终止策略 |
| 工具调用与设计 | Function Calling 原理；schema/描述写法；工具粒度；结果截断；工具多时按需加载；确认与白名单；幂等与超时 | `tools/__init__.py`、`tools/plan_tools.py`、`agent/toolset.py`、`ai_client.py`、`tools/cmd_exec.py` | MCP 客户端；工具级超时/重试/结构化错误返回 |
| 记忆系统 | 四层记忆；情景 vs 语义 vs 程序性；摘要滚动；检索打分（相关性×新鲜度×重要性）；去重合并；遗忘；向量 vs 关键词 vs 混合 | `memory/store.py`、`summarizer.py`、`extractor.py`、`retriever.py`、`vector.py`、`forget.py` | 记忆检索过程可视化（为什么召回了这条）；记忆导入导出已有 |
| 上下文工程 | 滑窗；字符/token 预算护栏；首尾保留式截断；历史裁剪；system prompt 重复开销；工具 schema 裁剪；prompt 前缀稳定利于缓存 | `ai_client._context_budget_guard`、`utils.smart_truncate`、`planner._trim_history`、`toolset.py` 阶段裁剪、终结型工具提前收尾 | 压缩前后 token 对比统计；上下文构成面板 |
| 可靠性与安全 | 最大轮次/步数封顶；防死循环；无进展早停；危险命令黑名单；白名单词边界与 shell 元字符；确认门 fail-closed；429/5xx 退避重试、4xx 不重试 | `agent/loop.py`、`tools/__init__.py`、`ai_client._create_completion`、`cmd_exec.py` | 运行 trace、耗时/成本监控、幂等封装 |
| 评测与可观测 | 任务完成率、工具调用准确率、延迟与 token 成本；离线回归测试；LLM-as-judge；trace 回放 | `AgentResult.usage`、`runner.py` 分阶段用量、`tests/test_smoke.py`（58 例） | `TraceEvent` 持久化；`lank eval` 任务集与断言；网页轨迹回放 |
| 多智能体与协议 | Sub-Agent、Handoff、多 Agent 的代价；MCP 的 Host/Client/Server 与三种能力；Skills 与 MCP 的边界 | 暂无 | 阶段 D 加 MCP 客户端；可选多 Agent 实验 |

## 4. 分阶段路线

### 阶段 A：可观测性 + 交互抽象 + 评测（功能地基）

1. **Trace 事件流**（重点）
   - 新增 `agent/trace.py`：`TraceEvent(run_id, ts, phase, type, data)`，事件类型如 `phase_start`、`plan_created`、`plan_confirmed`、`step_start`、`tool_call`、`tool_result`、`step_done`、`review`、`run_end`。
   - `AgentLoop.run()` 在关键节点发事件并落盘 `~/.lank/runs/<run_id>.jsonl`；`run_id` 放进 `AgentResult`。
   - 验收：`lank runs list` / `lank runs show <id>` 能回放一次任务的完整轨迹（含每步耗时与 token）。
2. **交互抽象**
   - 把"工具确认 / 计划确认 / 向用户提问"从 TUI 回调抽成可插拔 `Interaction` 接口，CLI、TUI、未来 Web 各自实现（Web 用 SSE 推送问题 + HTTP 回传答案）。
   - 验收：现有 TUI 测试与 headless `lank run` 行为不变，Web 适配器可独立单测。
3. **评测雏形**
   - `lank eval <suite>`：跑任务脚本，按断言（文件存在、内容包含、命令退出码）判分，输出通过率与 token 消耗对比。
   - 验收：至少一套离线用例，用于后续改提示词/模型时回归。

### 阶段 B：学习内容库 + 终端学习闭环

1. 内容目录（Markdown/JSON，网页可直接当数据源）：
   - `content/concepts/*.md`：每个概念固定结构 = 一句话定义 / 原理 / lank 代码位置 / 常见追问 / 延伸阅读。
   - `content/quiz/*.json`：题目、选项、答案、解析、难度、所属概念；首期覆盖上表 8 个主题 60~100 题。
2. `lank learn` 命令（CLI/TUI 均可）：
   - 浏览概念卡片；按主题/随机刷题；记录错题与掌握度到 `~/.lank/learn.json`；题目解析里给出源码路径。
3. 验收：终端内完成"看概念 → 刷题 → 跳源码验证"的闭环；题库可被后续网页原样加载。

### 阶段 C：网页 MVP

1. **后端**（FastAPI，复用现有 Python 包）：
   - `POST /api/runs`：提交任务，SSE 推送 trace 事件；`POST /api/runs/{id}/confirm`：回传确认/提问答案。
   - `GET /api/runs`、`GET /api/runs/{id}`：轨迹查询与回放。
   - `GET /api/memory`、`GET /api/content/concepts`、`GET /api/content/quiz`：记忆与学习内容。
   - `lank web` 启动本地服务（默认只听 127.0.0.1）。
2. **前端**（React + Vite 或轻量单页）：
   - 任务控制台：输入任务 → 实时看到 PLAN 计划卡片（确认/修改）→ 步骤时间线 → 工具调用卡片（参数/结果/是否需确认）→ REVIEW 结论。
   - Trace 回放：按时间轴展开一次历史任务，显示每步耗时、token 与分阶段成本。
   - 记忆面板：四层记忆浏览、检索测试（输入一句话看召回及打分原因）。
   - 学习中心：概念卡片 + 八股刷题 + 解析跳转对应源码。
3. 验收：本地一条命令起服务，浏览器完成"跑任务 + 看轨迹 + 刷题"；页面刷新后历史可回看。

### 阶段 D：进阶能力（可选，按兴趣）

- MCP 客户端：配置 MCP Server 后把其 Tools 接入 `tools` 注册表（对应"动态加载工具"考点）。
- 提示词/工具实验室：网页上改 `exec_prompt`、切换模型/阶段工具集，重跑同一任务对比 token 与结果。
- 多 Agent 实验：把一个步骤分派给子 Agent，观察上下文隔离带来的收益与成本。

## 5. 首期八股示例（答案都可在本仓库验证）

1. ReAct 的循环由哪三步组成？lank 里谁负责规划、执行、审核？→ Thought/Action/Observation；`planner.py` / `executor.py` / `reviewer.py`，由 `loop.py` 状态机串联。
2. Workflow 和 Agent 的区别？什么时候不该用 Agent？→ 流程由代码固定 vs 由模型决定下一步；任务确定、可用 if-else/固定脚本解决时不要上 Agent（更贵更慢更不稳定）。
3. 为什么 lank 的 PLAN 阶段只给模型 `submit_plan` / `ask_user` 两个工具？→ 按阶段裁剪 schema，既省每次请求重复下发的 token，也避免规划阶段越权执行。
4. 终结型工具（`submit_plan`/`step_done`/`submit_review`）为什么要提前结束工具循环？→ 结果已拿到，再请求一轮"收尾文本"纯属浪费一次 API 往返。
5. Agent 怎么防死循环？→ 最大工具轮数、最大步骤数、审核迭代上限、无进展早停、单步上下文预算护栏（见 `loop.py` / `ai_client.py`）。
6. 工具确认为什么必须 fail-closed？→ 无确认回调时若默认放行，危险工具会静默执行；lank 在无回调时直接拒绝并回填工具结果。
7. 命令白名单为什么要校验剩余部分的 shell 元字符？→ 防止 `git status && rm -rf /` 借前缀白名单绕过确认。
8. 记忆一般分哪几层？lank 的四层分别是什么？→ 工作记忆/情景/语义/程序性；对应 `memory/` 的会话摘要、facts、procedures 与任务内上下文。
9. 为什么不能把整段聊天记录都塞进上下文？→ token 线性增长、成本与延迟上升、超窗失败；lank 用滑动窗口 + 字符预算 + 摘要 + 按需检索注入。
10. 流式响应为什么容易统计不到 token？→ 需显式 `stream_options={"include_usage": True}`，否则 chunk 里没有 usage；lank 对不支持的供应商会自动降级重试。
11. 工具结果太长怎么处理？→ 首尾保留式截断（`smart_truncate`），保住开头结构和结尾结论，同时有字符预算护栏防单步上下文爆炸。
12. 为什么要做分阶段 token 统计？→ 定位成本大头（规划/执行/审核），指导裁剪工具、压缩提示词或换模型。

## 6. 参考（本仓库内）

- 架构与设计细节：`docs/design.md`
- 项目说明与配置：`README.md`
- 测试基线：`python -m unittest discover -s tests`
