# 装配上下文：工作台上只放当下要用的

> 第 3 步：把 system 提示、历史消息和当前任务拼成一次请求的 messages，并给历史装上字数预算。

## 这一步做什么

- 补全 `minilank/context.py` 的 `trim_history(messages, max_chars)` 与 `build_messages(...)`；
- 理解「历史不能无限长」：超预算时从最旧的消息开始丢，但最新一条至少保留。

## 在框架里的位置

`loop.run_agent` 每轮请求模型前都会调 `build_messages(system_prompt, history or [], task, max_history_chars)`，得到的列表直接传给 `llm.complete(messages, ...)`：

```text
[system 提示词] + [历史（按预算裁剪）] + [当前任务 user]
```

## 规则速查

`trim_history(messages, max_chars)`

| 情况 | 要求 |
|---|---|
| `max_chars <= 0` 或消息为空 | 返回 `[]` |
| 从哪头留 | 从**最新**往前累加，返回时保持原顺序 |
| 放不下 | 立刻停止，不跳过它去留更早的 |
| 最新一条就超预算 | 也要保留：浅拷贝并把 `content` 截到 `max_chars` 个字符 |
| 原数据 | 不修改原列表和原消息对象（用 `dict(msg)` 浅拷贝） |

`build_messages(system_prompt, history, task, max_history_chars=None)`

| 参数 | 要求 |
|---|---|
| `history` 为空 / `None` | 只有 system 和 user 两条 |
| `max_history_chars` 为 `None` | 不裁剪，但历史项仍是浅拷贝 |
| 否则 | 用 `trim_history(history, max_history_chars)` 裁剪 |
| 最后一条 | `{"role": "user", "content": task}` |

## 一步步写

### trim_history

1. 边界：`items = list(messages or [])`；`if not items or max_chars <= 0: return []`
2. 从后往前遍历，`kept` 倒着收集、`total` 记已保留字数：
   ```python
   kept = []
   total = 0
   for msg in reversed(items):
       content = str(msg.get("content", "") or "")
       copy = dict(msg)
       if not kept:                      # 最新一条：无论如何保留
           if len(content) > max_chars:
               copy["content"] = content[:max_chars]
               kept.append(copy)
               break
           kept.append(copy)
           total = len(content)
           if total >= max_chars:
               break
           continue
       if total + len(content) > max_chars:
           break                         # 放不下就停，不跳过
       kept.append(copy)
       total += len(content)
       if total >= max_chars:
           break
   ```
3. 恢复顺序：`kept.reverse()`；`return kept`

### build_messages

1. 处理历史：`items = list(history or [])`；给了 `max_history_chars` 就 `trim_history(items, max_history_chars)`，否则 `[dict(m) for m in items]`
2. 拼接返回：
   ```python
   return [{"role": "system", "content": system_prompt}] + items + [{"role": "user", "content": task}]
   ```

## 小例子

```python
msgs = [{"role": "user", "content": "a" * 5},
        {"role": "assistant", "content": "b" * 5},
        {"role": "user", "content": "c" * 5}]
trim_history(msgs, 10)
# [{"role": "assistant", "content": "bbbbb"}, {"role": "user", "content": "ccccc"}]
```

## 易错点

- 从后往前累加完忘了 `reverse()`：返回顺序会反过来。
- 最新一条超预算时返回 `[]` 或原样返回：要**截断后保留**。
- 截断时直接改原消息的 `content`：要先 `copy = dict(msg)`。
- 跳过放不下的消息继续看更早的：规则是**遇到就停**。

## 一句话记住

**上下文是有限的工作台：从新往旧留，放不下就停，至少留最新一条。**
