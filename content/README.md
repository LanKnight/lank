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
├── career/             # 求职向材料
│   └── interview-guide.md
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

当前内容：11 张概念卡 / 1 份求职指南 / 6 个题库分组 / 59 道题（持续扩充中）。

## 使用约定（给未来网页）

- 所有内容 UTF-8；JSON 可用 `json.load` 直接读取，不依赖第三方库。
- 网页加载：概念卡按 `slug` 索引；题库按 `concept` 或 `tags` 过滤；题干解析后可展示 `answer` / `key_points`，并跳转 `code_refs`；求职指南在 `career/interview-guide.md`。
- 进度、错题、掌握度属于用户运行态数据，**不写在本目录**（网页侧用 Prisma / 本地存储保存）。
- 内容来源均为公开资料的结构化整理（观点与事实以链接原文为准，不整篇搬运）；更新内容时同步维护 `retrieved_at` 与 `sources.json`。
