# RAG 知识库：先查证据，再回答

> 第 7 步：实现 `minilank/kb.py`——切块、抽关键词、按得分检索，没证据就拒答。

## 这一步做什么

- `chunk_text(text, size=20, overlap=5)`：固定窗口 + 重叠切块；
- `extract_keywords(text)`：英文/数字串 + 中文 2-gram；
- `retrieve(query, chunks, top_k=2)`：命中关键词的块按比例打分，0 分丢弃。

## 在框架里的位置

```text
文档 → chunk_text 切块 → 建索引（chunks 列表）
问题 → extract_keywords → retrieve(query, chunks, top_k)
     → [{"index": 0, "text": "...", "score": 1.0}, ...] → 交给模型当证据
```

## 规则速查

`chunk_text(text, size=20, overlap=5)`

| 情况 | 要求 |
|---|---|
| 参数非法 | `size <= 0`、`overlap < 0`、`overlap >= size` → `ValueError` |
| 空白文本 | `strip()` 后为空 → `[]` |
| 切法 | 从 0 开始每块取 `text[start:start+size]`；`start + size >= len(text)` 即最后一块；否则 `start += size - overlap` |

`extract_keywords(text)`

| 规则 | 例子 |
|---|---|
| 先 `lower()`；用 `[a-z0-9_]+` 取英文/数字串 | `"RAG"` → `"rag"` |
| 连续中文按 2-gram 切，长度 1 保留单字 | `"切块大小"` → `["切块", "块大", "大小"]` |
| 去重并保持首次出现顺序 | `"Hello hello world_1"` → `["hello", "world_1"]` |

`retrieve(query, chunks, top_k=2)`

| 规则 | 要求 |
|---|---|
| 提前返回 | query 没关键词、`top_k <= 0`、chunks 为空 → `[]` |
| 得分 | 命中关键词数 / 关键词总数（在块的小写文本里找），保留 4 位小数 |
| 拒答 | 得分为 0 的块直接丢弃 |
| 排序 | 得分高在前，同分按原下标；取前 `top_k` |
| 返回 | `[{"index": 原下标, "text": 块文本, "score": 分数}]` |

## 一步步写

### 1. chunk_text

```python
if size <= 0 or overlap < 0 or overlap >= size:
    raise ValueError("size/overlap 参数非法")
content = str(text or "")
if not content.strip():
    return []
chunks, start, n = [], 0, len(content)
while start < n:
    chunks.append(content[start:start + size])
    if start + size >= n:
        break
    start += size - overlap
return chunks
```

### 2. extract_keywords

```python
lowered = str(text or "").lower()
keywords, seen = [], set()
for token in re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", lowered):
    if "\u4e00" <= token[0] <= "\u9fff" and len(token) > 1:
        parts = [token[i:i + 2] for i in range(len(token) - 1)]
    else:
        parts = [token]
    for part in parts:
        if part not in seen:
            seen.add(part)
            keywords.append(part)
return keywords
```

### 3. retrieve

1. `keywords = extract_keywords(query)`；无关键词 / `top_k <= 0` / 无 chunks → `return []`
2. 逐块算 `matched = sum(1 for kw in keywords if kw in chunk.lower())`；`matched == 0` 跳过
3. `hits.append((round(matched / len(keywords), 4), index, text))`
4. `hits.sort(key=lambda item: (-item[0], item[1]))`，取前 `int(top_k)` 转成返回格式

## 小例子

```python
chunk_text("abcdefghij", size=4, overlap=1)      # ["abcd", "defg", "ghij"]
extract_keywords("RAG 的切块大小")                # ["rag", "的切", "切块", "块大", "大小"]
retrieve("切块大小", ["切块大小要按文档结构调整", "今天天气不错", "切块大小和 overlap 需要一起调"])
# 命中两块，得分都是 1.0；第二条（天气）得分为 0 被拒答
```

## 易错点

- 没先校验 `overlap >= size`：步长 `size - overlap <= 0` 会死循环。
- 中文切 2-gram 用 `range(len(token))` 会多出 1 个字的不完整片段：要 `range(len(token) - 1)`。
- 得分为 0 的块也返回：破坏了「没命中就拒答」的语义。
- 排序用 `sort(key=score, reverse=True)`：同分顺序会乱，要带上原下标。

## 一句话记住

**RAG 的最小闭环：切得开、抽得出、搜得准，没证据就不答。**
