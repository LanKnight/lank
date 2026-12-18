# 记忆系统

> 主题：记忆 ｜ 难度：进阶 ｜ 关联代码：`lank/memory/store.py`、`summarizer.py`、`extractor.py`、`retriever.py`、`vector.py`、`forget.py`、`lank/memory_cli.py` ｜ 更新：2026-12-18

## 一句话

记忆是让 Agent 在「当前上下文窗口」之外仍能记住、找回并使用信息的一套机制，核心问题不是「存什么」，而是**写什么、怎么取、如何更新与遗忘**。

## 核心要点

- **分层**：
  - 工作记忆：当前任务/对话内的消息与中间结论（受上下文窗口限制）。
  - 情景记忆：历史会话的摘要（会话结束总结、长会话增量压缩）。
  - 语义记忆：事实、偏好、用户画像（结构化为主）。
  - 程序性记忆：成功任务沉淀的可复用流程/步骤模式。
- **写入策略**：不要每轮都写（容易膨胀、噪音多）；更稳的是会话结束后异步抽取/总结，并判断是否值得长期保留；区分事实与推断，带来源与时间。
- **检索策略**：
  - 显式偏好（如「回答尽量简短」）优先结构化存储 + 固定注入，比向量召回可靠——向量检索不保证召回。
  - 非结构化历史/文档用向量或关键词检索；评分常见组合：相关性 × 新鲜度 × 重要性，取 top_k 并控制注入字符上限。
  - 混合检索（关键词 + 向量 + 可选 rerank）通常比单一方式更稳。
- **更新与去重**：近似事实合并（提及次数、重要性累加）；冲突时按来源/时间处理。
- **遗忘**：低价值/过期条目清理、容量上限、TTL；防止长期记忆变成 token 炸弹。
- **Memory 与 RAG 的区别**：RAG 面向外部知识库检索并生成答案（关注切块/引用/召回），Memory 是 Agent 自身状态与经验；实现上可共享向量检索组件。

## lank 代码对照

- `store.py`：`history/` 原始会话、`summaries.json`（情景）、`facts.json`/`profile.json`（语义）、`procedures.json`（程序性）。
- `summarizer.py`：会话结束总结 + 长会话增量总结（`memory_long_session_threshold`）。
- `extractor.py`：会话后自动抽取画像事实（`memory_auto_extract`）。
- `retriever.py`：关键词加权检索（`memory_relevance_weight` / `freshness` / `importance`，`memory_top_k`），近似去重（`memory_dedup_similarity`），注入预算 `memory_max_inject_chars`。
- `vector.py`：可选本地向量（fastembed，`memory_vector_enabled`），未安装/失败自动降级关键词路径。
- `forget.py`：容量与清理策略（`memory_max_facts`）。
- 工具暴露：`memory_search` / `memory_recall` / `memory_remember` / `memory_forget`。
- 外部知识库（RAG）：`lank/kb.py` + `kb_ingest`/`kb_search`/`kb_list` 是独立于记忆的文档知识库（切块/引用/防注入边界）；两者都可复用 `memory/vector.py` 的可选本地向量后端，详见 `concepts/rag.md`。
- 可解释性：`search_*` 结果附带 `explain`（rel/keyword/sem/fresh/imp 分量）；`retriever.explain_retrieval(query)` 返回候选明细与最终注入文本；`lank memory explain <查询>` 命令行查看；检索/注入在 trace 中写 `memory_retrieve` / `memory_inject` 事件，供网页面板展示「为什么召回了这条」。

## 常见误区与追问

- 误区：把所有聊天记录都塞进向量库当「长期记忆」——噪声大、不保证召回、难以更新与遗忘。
- 追问：为什么 lank 的画像事实既存 `facts.json` 又注入系统提示词？——结构化事实按相关性×重要性排序后固定注入（有条数与字符上限），比每次向量召回更稳定。
- 追问：程序性记忆是做什么的？——任务交付成功后，把已完成步骤沉淀为可复用流程，规划阶段按相关性注入参考套路。
- 追问：程序性记忆和 Skill 式流程有什么区别？——程序性记忆是 Agent 从成功任务**自动沉淀**的步骤摘要（`procedures.json`）；Skill 是用户/团队**显式编写**的 `SKILL.md` 可复用流程，按「索引 → `load_skill` 正文」渐进披露（`lank/skills.py`）；两者互补，前者偏经验复用，后者偏规范流程。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`csdn-agent-qa`
