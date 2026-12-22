# content/ —— 学习内容数据层

> 这里保存从公开资料整理出的学习内容与八股题库，供后续网页（lankhub 学习模块）直接消费。
> 本目录只放数据，不放业务代码；与 lank 源码的对应关系写在概念卡的「lank 代码对照」一节。

## 目录结构

```
content/
├── README.md            # 本文件：数据契约
├── sources.json         # 资料索引（外部课程 / 文章 / 题库，含 URL、摘要、知识点）
├── concepts/            # 概念卡片（Markdown，一个知识点一张卡）
│   ├── agent-basics.md
│   ├── react-planning.md
│   ├── tool-calling.md
│   ├── memory.md
│   ├── rag.md
│   ├── api-engineering.md
│   ├── context-engineering.md
│   ├── reliability-security.md
│   ├── evaluation-observability.md
│   ├── multi-agent-protocols.md
│   └── frameworks.md
├── career/              # 求职向材料
│   └── interview-guide.md
├── course/              # ★ 闯关学习路线（一条龙课程）
│   ├── curriculum.json  # 6 章 14 关编排（关卡元数据 / 八股题号 / 图类型 / 练习 / 源码对照）
│   ├── exercises.json   # 9 个代码实战（prompt / starter_code / tests / hints / solution）
│   └── lessons/         # 14 份关卡讲义（Markdown）
│       ├── 01-what-is-agent.md
│       ├── 02-react-loop.md
│       ├── ...
│       └── 14-boss.md
└── quiz/                # 八股题库（JSON，按分组存放）
    ├── 01-foundations.json
    ├── 02-tools-context.json
    ├── 03-memory-reliability.json
    ├── 04-eval-protocols.json
    ├── 05-rag-api.json
    └── 06-career-interview.json
```

## sources.json 字段

数组，每个元素：

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 稳定唯一标识（kebab-case），题库与概念卡用它引用 |
| `title` | string | 资料标题 |
| `author` | string | 作者/机构 |
| `url` | string | 原始地址 |
| `type` | string | 类型：learning-route / course / book / article / question-bank / site |
| `language` | string | 主要语言 |
| `retrieved_at` | string | 检索/整理日期（ISO） |
| `summary` | string | 这段资料讲什么、适合怎么用 |
| `key_topics` | string[] | 提炼出的知识点/章节大纲（用于后续课程映射） |
| `notes` | string | 使用注意（版权、访问限制、可信度等） |

## 概念卡约定（concepts/*.md）

文件名即 `slug`（如 `agent-basics`），题库中的 `concept` 字段引用该 slug。每张卡固定结构：

```markdown
# 标题

> 主题：... ｜ 难度：入门/进阶/高级 ｜ 关联代码：... ｜ 更新：YYYY-MM-DD

## 一句话
## 核心要点
## lank 代码对照
## 常见误区与追问
## 参考来源（写 sources.json 里的 id）
```

正文为通用 Agent 知识，尽量少绑定某个具体框架；代码对照部分映射到 lank 真实文件，便于网页做「点击跳到源码/实验」。

## 题库 JSON 字段（quiz/*.json）

每个文件是一个数组，元素为一道题：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `id` | string | 是 | 稳定唯一，如 `qf-001`；后续调整题目不要改 id，可标记 deprecated |
| `concept` | string | 是 | 对应 `concepts/<slug>.md` |
| `difficulty` | string | 是 | `basic` / `intermediate` / `advanced` |
| `type` | string | 是 | 当前均为 `qa`（问答卡/自测）；后续可扩展 `single_choice`（增加 `options`、`answer_index`） |
| `question` | string | 是 | 题干 |
| `answer` | string | 是 | 参考答案（面试口语版，2~5 句） |
| `key_points` | string[] | 是 | 得分点/关键词，用于自评或 AI 判分 |
| `code_refs` | string[] | 否 | 关联 lank 源码路径（相对仓库根） |
| `source_ids` | string[] | 否 | 参考的 sources.json id |
| `tags` | string[] | 否 | 主题标签（如 `react`、`tool-calling`、`mcp`） |

题号分配：

- `qf-*`：Agent 基础与 ReAct/规划（01-foundations）
- `qt-*`：工具调用与上下文工程（02-tools-context）
- `qm-*`：记忆与可靠性/安全（03-memory-reliability）
- `qe-*`：评测/观测与协议/多智能体（04-eval-protocols）
- `qr-*`：RAG 知识库（05-rag-api）
- `qapi-*`：API 工程与模型接入（05-rag-api）
- `qfw-*`：框架对比与选型（06-career-interview）

当前内容：11 张概念卡 / 1 份求职指南 / 6 个题库分组 / 59 道题 / 项目搭建路线 5 阶段 15 步（14 个代码模块 / 80 条隐藏断言 / 7 个骨架文件 / 16 个结构可视化）。

## 项目搭建路线数据契约（course/）

- `curriculum.json`：`{version, title, subtitle, intro, project, stages[], steps[]}`
  - `project`：`{name, package, root, desc, tree[]}`；`tree[]` 条目 `{path, role, step|null}`，`step=null` 表示骨架提供文件（必须存在于 `project/` 下），否则指向补全它的步骤
  - `stages[]`：`{id, no, title, subtitle, desc}`（5 个阶段：先立骨架 / 上下文与工具 / 记忆与知识 / 可靠性与可观测 / 装上大脑，交付项目）
  - `steps[]`：`{id, stage, order, title, subtitle, goal, file, file_action, outputs[], duration, diagram, extra_diagrams?[], concept, quiz_ids[], exercise, read_files?[], lank_refs[], sources[], interview_tip, lesson}`
    - `file`：本步要补全的项目文件路径（收尾步骤为 `null`）；有 `exercise` 时必须与练习的 `target_file` 一致
    - `diagram` / `extra_diagrams`：对应 `web/diagrams.js` 的 16 种可视化类型
    - `quiz_ids`：只作为该步「面试怎么问」的参考题（不影响完成条件）；15 步恰好覆盖全部 59 道题且互不重复
- `exercises.json`：`{exercise_id: {id, title, target_file, language, prompt, starter_code, tests[], hints[], solution}}`
  - `target_file`：目标模块在项目里的相对路径（如 `minilank/agent/loop.py`）；`starter_code` / `solution` 都是完整文件内容；`starter_code` 带「第 N 步」编号 TODO 脚手架（至少含一处 `# TODO` 与 `raise NotImplementedError`）
  - `tests[]`：`{name, code, hint}`（Python 断言片段；`solution` 变量即被导入的目标模块，测试也可以 `from minilank.tools import ToolRegistry` 使用项目里的其他模块；`hint` 是中文「怎么改」提示，测试失败时随结果回传并由页面显示）
  - `prompt`：页面代码区上方的精简题面；`hints[]`：折叠区的复用提示
- `project/`：mini-lank 项目骨架（`run.py`、`README.md`、`minilank/__init__.py`、`minilank/llm.py`、`minilank/prompts.py`、`minilank/tools/errors.py`、`minilank/agent/__init__.py`）；不得包含任何 `target_file`
- `lessons/*.md`：每步施工讲义（Markdown，支持标题/列表/引用/表格/代码块/行内代码与加粗）；统一结构：这一步做什么 → 在框架里的位置 → 规则速查 → 一步步写（含关键代码片段）→ 小例子 / 易错点 → 一句话记住（步骤页渲染时跳过一级标题，避免与页面标题重复）
- 项目态测试（`lank/course.py`）：`run_exercise(id, code, files)` 组装「骨架 + 各练习参考实现 + 用户草稿 `files`（只允许目标文件路径）+ 本次 `code`」，子进程导入目标模块执行隐藏测试；`export_project(files)` 导出 `mini-lank.zip` 并附 `PROGRESS.md`
- 完成逻辑（前端）：代码步骤需隐藏测试全部通过，收尾步骤读完即可；点「完成这一步」解锁下一步。进度与草稿存本机 `localStorage`（`lank.course.progress.v2`、`lank.course.drafts.v2`），八股进度与 `lank.quiz.progress.v1` 互通。
- 新增/调整步骤时用 `lank/course.py` 的 `load_curriculum()` 校验引用完整性（阶段/题库/练习/目标文件/骨架文件/概念卡/讲义/图类型）。

## 使用约定（给未来网页）

- 所有内容 UTF-8；JSON 可用 `json.load` 直接读取，不依赖第三方库。
- 网页加载：搭建路线读 `course/curriculum.json`、`course/project/`（骨架文件）与 `lessons/*.md`；概念卡按 `slug` 索引；题库按 `concept` 或 `tags` 过滤；题干解析后可展示 `answer` / `key_points`，并跳转 `code_refs`；求职指南在 `career/interview-guide.md`。
- 进度、错题、掌握度属于用户运行态数据，**不写在本目录**（网页侧用 Prisma / 本地存储保存）。
- 内容来源均为公开资料的结构化整理（观点与事实以链接原文为准，不整篇搬运）；更新内容时同步维护 `retrieved_at` 与 `sources.json`。
