# RAG 知识库：先查证据，再回答

记忆解决「记住用户」，这一课解决「查得到资料」：写 `minilank/kb.py`，做一个不依赖向量库的最小 RAG 层。

## 这一步做什么

- 理解 RAG 的离线入库与在线检索两个阶段；
- 补全 `chunk_text(text, size=20, overlap=5)`：固定窗口切块；
- 补全 `extract_keywords(text)`：英文/数字串 + 中文 2-gram 关键词；
- 补全 `retrieve(query, chunks, top_k=2)`：按命中比例打分、排序、丢弃 0 分块（拒答）、返回带分数的证据。

## 在框架里的位置

`kb.py` 和 `memory.py` 一样，是装配层可以按需接入的知识模块：

```
离线：原始文档 ──chunk_text──► 文本块列表 chunks          ← 本步
在线：用户问题 query
        │
        ▼
retrieve(query, chunks, top_k=2)                          ← 本步
        │  关键词 = extract_keywords(query)
        │  每块得分 = 命中关键词数 / 关键词总数（0 分丢弃）
        ▼
[{"index": i, "text": "...", "score": 0.75}, ...]
        │
        ▼
拼成带编号的证据喂给模型（要求引用 [1]），没命中就拒答
```

mini-lank 用「关键词 + 中文 2-gram」替代 embedding，是为了零依赖、可离线测试、打分完全可解释。真实项目里 lank 的 `kb.py` 默认也是关键词检索，装了 fastembed 才启用向量混合检索。

## 核心知识：RAG 两阶段

**离线入库**：加载文档 → 解析清洗 → 切块（chunk）→ 可选 Embedding → 建索引并保存文本与元数据（`doc_id / title / source / chunk_index`）。

**在线检索**：查询理解/改写 → 检索候选 → 可选 Rerank 精排 → 拼装带编号的上下文 → 生成并要求引用；证据不足要拒答或明确说明「知识库里没有找到依据」。

### 切块：块大小与 overlap 怎么权衡

- **块太小**：语义被切碎，单个块缺少上下文，检索命中后也答不完整；
- **块太大**：一个块里混进多个主题，相似度被稀释、命中噪音大、占用上下文预算；
- **overlap**：让相邻块共享一部分文字，避免关键句刚好被切断；但 overlap 过大会增加索引体积与重复命中；
- 常见策略还有按段落/标题/代码块等结构切分、父子块（小块检索、大块给上下文）、语义切块。

经验值：几百字到 ~1000 token 一段，overlap 取块大小的 10%~20%，再用评测集调。

## 动手之前：接口与规则

### 1. `chunk_text(text, size=20, overlap=5)`

- 从位置 0 开始，每块取 `text[start:start+size]`；
- 若 `start + size >= len(text)` 则这是最后一块，结束；否则下一次从 `start + (size - overlap)` 继续；
- 参数非法：`size <= 0`、`overlap < 0`、`overlap >= size` → `ValueError`（`overlap >= size` 会死循环）；
- 空白文本（`strip()` 后为空）返回 `[]`；返回字符串列表。

### 2. `extract_keywords(text)`

- 先转小写；用正则 `[a-z0-9_]+|[\u4e00-\u9fff]+` 切出英文/数字串与连续中文串；
- 英文/数字串整体作为一个关键词；
- 中文串按 2-gram 切：长度 1 时保留单字；例如 `"切块大小"` → `["切块", "块大", "大小"]`；
- 返回**去重**后的列表（保持首次出现顺序）；`None` / 空串返回 `[]`。

### 3. `retrieve(query, chunks, top_k=2)`

- 关键词由 `extract_keywords(query)` 得到；query 没有关键词、`top_k <= 0` 或 `chunks` 为空 → `[]`；
- 每个块得分 = 命中关键词数 / 问题关键词总数（0~1；关键词出现在块文本的小写形式中即命中）；
- **得分为 0 的块直接丢弃**（没有证据就拒答）；按得分从高到低排序，同分保持块原来的先后顺序；取前 `top_k` 个；
- 返回 `[{"index": 原下标, "text": 块文本, "score": 得分（保留 4 位小数）}]`。

示例：

```python
chunks = ["切块大小要按文档结构调整", "今天天气不错", "切块大小和 overlap 需要一起调"]
retrieve("切块大小", chunks, top_k=2)
# [{"index": 0, "text": "切块大小要按文档结构调整", "score": 1.0},
#  {"index": 2, "text": "切块大小和 overlap 需要一起调", "score": 1.0}]
```

## 实现思路

```python
def extract_keywords(text):
    lowered = str(text or "").lower()
    keywords, seen = [], set()
    for token in re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", lowered):
        if "\u4e00" <= token[0] <= "\u9fff":
            parts = [token] if len(token) == 1 else [token[i:i + 2] for i in range(len(token) - 1)]
        else:
            parts = [token]
        for part in parts:
            if part and part not in seen:
                seen.add(part)
                keywords.append(part)
    return keywords
```

`retrieve` 用 `(score, index, text)` 收集有命中的块，按 `(-score, index)` 排序，最后用 `round(matched / len(keywords), 4)` 保留 4 位小数。为什么中文用 2-gram？中文没有天然空格分词，连续中文按两字滑窗切能低成本地覆盖大多数词，同时比单字更有区分度。

## 常见坑

- `overlap >= size` 没拦住 → `while` 循环里 `start` 不前进，死循环超时；
- 中文用空格切词 → 整段中文变成一个 token，永远匹配不上；用单字又太容易误命中；
- 得分用「命中次数」而不是「命中比例」→ 长块天然占便宜；本练习明确用比例，且同分按原下标稳定排序；
- 没有过滤 0 分块 → 问一个知识库里没有的问题也会「检索」出几块，模型容易硬答；
- 英文匹配 `kw in lowered` 是子串判断，测试数据里避免了 `rag`/`storage` 这类歧义；真实项目里英文词应按词边界匹配，或直接换向量/BM25。

## 面试会怎么问（八股要点）

- **RAG 两阶段流程？** 离线：加载 → 清洗 → 切块 → Embedding/索引 → 存储文本与元数据；在线：查询改写 → 检索 → 重排 → 拼装带编号上下文 → 生成并引用 → 证据不足拒答。
- **RAG 怎么评估？** 检索侧和生成侧分开评：检索看 Hit@k、Recall@k、MRR、NDCG；生成看忠实度（是否只用证据）、答案正确性、引用准确率、拒答正确率。只看最终回答分不清是「没召回」还是「召回对了但生成错」。
- **怎么降低幻觉？** 强制引用、证据不足就拒答、限制温度、让模型只根据给定材料回答、必要时用二次校验/LLM-as-judge 评估忠实度。
- **关键词 / 向量 / 混合检索的取舍？** 关键词可解释、擅长精确标识符；向量擅长同义改写；混合效果通常最好但需要调融合权重和 embedding 成本。

## 对照 lank 源码

- `lank/kb.py`：切块（支持中文 2-gram 关键词 + 可选 fastembed 向量）、入库与检索、引用格式；
- `lank/kb_eval.py`：Hit@k / Recall / MRR / NDCG 与拒答指标怎么算；
- `lank/tools/kb_tools.py`、`lank/kb_cli.py`：知识库如何作为工具接入 Agent，以及命令行入口。

## 一句话记住

**RAG 的底线是「先有证据，再回答」：切块要重叠防切断，检索要可解释打分，没命中就返回空、明确拒答。**
