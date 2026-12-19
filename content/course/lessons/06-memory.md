# 记忆检索：记住该记的，召回该召回的

工具层已经能让项目动手了。这一课给项目装上「记性」：`minilank/memory.py`，从一堆长期记忆里挑出当下最该看的几条。

## 这一步做什么

- 理解 Agent 记忆的四层分层，以及「写入、检索、更新、遗忘」四个环节；
- 补全 `rank_memories(query_keywords, memories, top_k=3)`：按相关性、新鲜度、重要性加权打分并重排；
- 保证同分时顺序稳定、不修改输入、支持空关键词与 `top_k` 边界。

## 在框架里的位置

`memory.py` 不在主循环里，而是被装配层或使用者在调用循环之前使用：

```
用户的长期记忆（每条：text / freshness / importance）
        │  query_keywords = 从当前任务里抽出的关键词
        ▼
rank_memories(query_keywords, memories, top_k=3)     ← 本步（minilank/memory.py）
        │  返回 top_k 条最值得回忆的文本
        ▼
拼成 memory_block 字符串 → run_agent(..., memory_block=...) → 进入系统提示词
```

第 12 步的 `run_agent` 已经预留了 `memory_block` 参数：记忆模块只负责「选哪些、怎么排」，注入多少、怎么截断由上下文与提示词层决定。这种拆分让记忆打分可以独立测试和解释。

## 核心知识：四层记忆

| 层 | 存什么 | 怎么来 | 生命周期 |
|---|---|---|---|
| 工作记忆 | 当前任务的消息、计划、观察 | 运行中即时维护（就是 `messages`） | 一次运行 |
| 情景记忆 | 每次会话的摘要 | 会话结束或长会话自动总结 | 跨会话，按时间检索 |
| 语义记忆 | 长期事实、用户画像与偏好 | 对话抽取 + 显式 `remember` | 长期，可更新/遗忘 |
| 程序性记忆 | 成功任务沉淀的可复用流程 | 任务交付成功后自动沉淀 | 长期，随经验演化 |

长期记忆系统要回答四个问题：**写入**（什么值得记、去重、来源）、**检索**（怎么在有限 token 里召回最相关的）、**更新**（新事实覆盖旧事实、冲突处理）、**遗忘**（过期、低价值、用户要求删除）。

## 为什么检索打分要可解释

如果只按「相关」排序，用户问「我之前说过什么」时，一条三个月前随口提的偏好可能压过昨天刚确认的事实。工业界常见的做法是多因子加权，每个因子都能单独解释：

```
score = 0.4 × relevance + 0.3 × freshness + 0.3 × importance
```

- **relevance**：命中关键词数 / 关键词总数（大小写不敏感，关键词出现在 `text` 中即命中；关键词为空时 `relevance = 0`）；
- **freshness**：新鲜度（0~1，越新越高，由存储层维护）；
- **importance**：重要性（0~1，抽取时估计或显式指定）。

权重怎么定没有标准答案，重要的是**能说出为什么这样加权**，并且把它写进日志/解释输出里。lank 里更完整的实现还会把相关性、新鲜度、重要性逐维分数展示出来（`lank memory explain`），方便排查「为什么召回了这条、为什么没召回那条」。

关键词检索、向量检索、混合检索的取舍：

| 方式 | 优点 | 缺点 |
|---|---|---|
| 关键词 | 可解释、精确匹配名字/编号/代码标识符、零依赖 | 不认同义词、口语改写 |
| 向量 | 语义相近也能召回 | 不可解释、对精确 token 弱、需要 embedding 成本 |
| 混合 | 互补，工程上通常用 RRF 或加权融合 | 调参与运维更复杂 |

**显式偏好不要只靠向量**：用户明确说「以后回答都用中文」「我不吃香菜」这类硬约束，最好单独存成结构化事实并在提示里直接给出，而不是指望相似度检索每次都能召回且不被其他记忆挤掉。

## 动手之前：接口与规则

```python
rank_memories(query_keywords, memories, top_k=3) -> list[str]
```

- `query_keywords`：关键词字符串列表（可能为空，元素可能大小写混杂）；空字符串关键词忽略；
- `memories`：每条是 `{"text": str, "freshness": float, "importance": float}`（字段缺失按 `0.0` 算）；
- `relevance = 命中关键词数 / 关键词总数`（大小写不敏感：把关键词和 `text` 都转小写再判断 `keyword in text`）；关键词为空时 `relevance = 0.0`；
- `score = 0.4 * relevance + 0.3 * freshness + 0.3 * importance`；
- 按 `score` 从高到低排序，**同分保持原有先后顺序**；返回前 `top_k` 条的 `text` 列表；
- `top_k <= 0` 返回 `[]`；不修改输入列表和记忆对象。

## 实现思路

```python
keywords = [str(k).lower() for k in (query_keywords or []) if str(k)]
scored = []
for index, memory in enumerate(memories or []):
    text = str(memory.get("text", ""))
    lowered = text.lower()
    if keywords:
        hits = sum(1 for kw in keywords if kw in lowered)
        relevance = hits / len(keywords)
    else:
        relevance = 0.0
    score = (0.4 * relevance
             + 0.3 * float(memory.get("freshness", 0.0))
             + 0.3 * float(memory.get("importance", 0.0)))
    scored.append((score, index, text))
scored.sort(key=lambda item: (-item[0], item[1]))   # 同分用 index 兜底，稳定
return [text for _score, _index, text in scored[:max(0, int(top_k))]]
```

## 常见坑

- 用 `sort(key=lambda x: x[0], reverse=True)` 排序：同分时顺序不保证稳定（或者被反过来），要用 `(-score, index)` 显式稳定排序；
- 空关键词时直接返回原顺序、没乘权重：空关键词时 `relevance = 0`，仍然要按 `0.3*freshness + 0.3*importance` 排序；
- `query_keywords` 里有空字符串导致除零或把分母算大；
- 关键词大小写不统一，导致 `RAG` 匹配不到 `rag`；
- 原地 `memories.sort(...)` 改动了调用方的列表。

## 面试会怎么问（八股要点）

- **记忆怎么分层？** 工作 / 情景 / 语义 / 程序性四层；能各举一个例子，并说明它存在哪、什么时候用。
- **长期记忆要考虑哪些环节？** 写入（抽取、去重、来源）、检索（多因子打分、top_k、注入上限）、更新（覆盖、冲突、版本）、遗忘（过期、低价值、用户删除、隐私合规）。
- **为什么注入要设上限？** 记忆是参考信息，不是当前任务；塞太多会稀释注意力、挤占上下文预算，甚至被旧记忆带偏（上下文污染）。防护：top_k 上限、每条长度上限、总字符上限、只注入与当前任务相关的。
- **关键词 / 向量 / 混合检索怎么选？** 关键词适合精确标识符且可解释；向量适合语义近似；混合通常效果最好但更复杂；冷启动可以先关键词，有数据后再评估是否加向量。

## 对照 lank 源码

- `lank/memory/retriever.py`：`explain_retrieval` 的三维打分与「为什么召回」解释输出；
- `lank/memory/store.py`、`lank/memory/summarizer.py`、`lank/memory/forget.py`：记忆的写入、总结与遗忘；
- `lank/tools/memory_tools.py`：模型如何通过工具显式 `remember`。

## 一句话记住

**记忆召回不是「取最新几条」，而是相关性、新鲜度、重要性加权后的可解释 top_k；每条召回都要能说出为什么是它。**
