# 记忆检索：记住该记的，召回该召回的

> 第 6 步：给 mini-lank 装上可解释的记忆召回——`0.4 × 相关性 + 0.3 × 新鲜度 + 0.3 × 重要性`。

## 这一步做什么

- 补全 `minilank/memory.py` 的 `rank_memories(query_keywords, memories, top_k=3)`；
- 记住这个公式不仅为了得分，更是为了让召回结果**能解释**（面试常问：记忆怎么排序？）。

## 在框架里的位置

`loop.run_agent` 接收一个 `memory_block` 字符串并塞进系统提示词。进入循环前，用本函数从记忆库里挑出最相关的几条，拼成 `memory_block`：

```text
memories（text / freshness / importance） + query_keywords
        ↓ rank_memories
[最值得记住的 top_k 条 text] → 拼成 memory_block → build_system_prompt(...)
```

## 规则速查

| 公式 / 规则 | 要求 |
|---|---|
| 相关性 | `relevance = 命中关键词数 / 关键词总数`；大小写不敏感；关键词为空时 `relevance = 0` |
| 得分 | `score = 0.4 * relevance + 0.3 * freshness + 0.3 * importance` |
| 排序 | `score` 从高到低；**同分保持原顺序** |
| 返回 | 前 `top_k` 条的 `text` 列表；`top_k <= 0` 返回 `[]` |
| 输入 | 不修改 `memories` |

## 一步步写

1. **小写关键词**：`keywords = [str(k).lower() for k in (query_keywords or []) if str(k)]`
2. **逐条打分**（用 `enumerate` 拿到原下标）：
   ```python
   hits = sum(1 for kw in keywords if kw in text.lower())
   relevance = hits / len(keywords) if keywords else 0.0
   score = 0.4 * relevance + 0.3 * freshness + 0.3 * importance
   scored.append((score, index, text))
   ```
3. **排序**：`scored.sort(key=lambda item: (-item[0], item[1]))`（同分时下标小的在前）
4. **截取**：`return [text for _score, _index, text in scored[:max(0, int(top_k))]]`

## 小例子

```python
memories = [
    {"text": "用户喜欢架构设计", "freshness": 1.0, "importance": 1.0},   # 0.4*1 + 0.3 + 0.3 = 1.0
    {"text": "用户喜欢喝咖啡",  "freshness": 1.0, "importance": 0.3},   # 0.4*0 + 0.3 + 0.09 = 0.39
    {"text": "架构设计评审流程", "freshness": 0.2, "importance": 0.5},   # 0.4*1 + 0.06 + 0.15 = 0.61
]
rank_memories(["架构"], memories, top_k=3)
# ["用户喜欢架构设计", "架构设计评审流程", "用户喜欢喝咖啡"]
```

## 易错点

- 用 `reverse=True` 排序会破坏同分顺序：用 `(-score, index)` 升序最稳。
- 关键词为空忘了特判：`0 / 0` 会 `ZeroDivisionError`。
- 返回了 `memories` 里的 dict 而不是 `text` 字符串。

## 一句话记住

**记忆打分要可解释：相关性 + 新鲜度 + 重要性，每一条分数都能算给面试官看。**
