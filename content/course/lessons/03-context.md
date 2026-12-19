# 装配上下文：工作台上只放当下要用的

模型每次被调用时，看到的只有 `messages`。这一课写 `minilank/context.py`，决定**每次往模型面前摆什么**。

## 这一步做什么

- 理解一次请求的上下文由哪几部分组成；
- 补全 `trim_history(messages, max_chars)`：按字符预算从最新消息往前保留历史；
- 补全 `build_messages(system_prompt, history, task, max_history_chars)`：拼成 `[system, ...历史, user]`。

## 在框架里的位置

`context.py` 被第 12 步的 `run_agent` 调用，是模型请求的直接上游：

```
prompts.build_system_prompt(tool_names, memory_block) → system_prompt
history（可选的旧对话） + task（本次任务）
        │
        ▼
build_messages(system_prompt, history, task, max_history_chars)   ← 本步
        │
        ▼
messages = [{"role": "system", ...}, ..., {"role": "user", "content": task}]
        │
        ▼
llm.complete(messages, tools=registry.schema())
```

`run_agent` 只会在第一次组装时调用它；之后的工具调用往返会直接往 `messages` 末尾追加 assistant / tool 消息。所以 `build_messages` 不需要知道工具的存在，只负责「开场白」。

## 核心知识：上下文里到底有什么

一次请求里模型看到的内容通常有五类：

1. **系统提示词**：角色、规则、可用工具清单、长期记忆片段（`memory_block`）；
2. **历史对话**：之前的用户消息与助手回复（可能被裁剪 / 摘要）；
3. **当前任务**：本次用户输入；
4. **工具定义**：随 `tools` 参数传入的 schema（不在 messages 文本里，但同样占 token）；
5. **工具结果**：循环中回填的观察（第 12 步追加）。

信息不是越多越好：无关内容会分散注意力（**上下文污染**），过长会让模型抓不住重点、成本也线性上涨（**上下文腐烂 / context rot**）。工程手段包括：按阶段裁剪工具、截断工具输出、只保留最近历史、限制记忆注入条数、保持提示词前缀稳定以命中 Prompt Caching。

## 动手之前：接口与规则

### `trim_history(messages, max_chars)`

- `messages` 每条形如 `{"role": "user", "content": "..."}`，`content` 长度按 `str(m.get("content", "") or "")` 算；
- 从**最新**消息往前保留，直到保留消息的 `content` 总长不超过 `max_chars`；
- 返回保持**原先后顺序**的列表，不修改原列表和原消息对象（用 `dict(msg)` 浅拷贝）；
- 一旦遇到放不下的消息就**停止**，不能跳过它去保留更早的消息（否则历史会断档）；
- **总是至少保留最新一条**：如果它自己就超预算，把它的 `content` 截断到 `max_chars` 个字符；
- `max_chars <= 0` 或空列表 → `[]`。

### `build_messages(system_prompt, history, task, max_history_chars=None)`

- 返回 `[{"role": "system", "content": system_prompt}] + 历史 + [{"role": "user", "content": task}]`；
- `history` 为空或 `None` → 只有 system 和 user；
- `max_history_chars is None` 表示不裁剪，否则调用 `trim_history`；
- 不修改传入的 `history`，历史项在结果里是浅拷贝。

## 实现思路

```python
# trim_history
items = list(messages or [])
if not items or max_chars <= 0:
    return []
kept, total = [], 0
for msg in reversed(items):
    content = str(msg.get("content", "") or "")
    if not kept:                      # 最新一条：无论如何都要保留
        copy = dict(msg)
        if len(content) > max_chars:
            copy["content"] = content[:max_chars]
        kept.append(copy)
        total = len(copy["content"])
        if total >= max_chars:
            break
        continue
    if total + len(content) > max_chars:
        break                         # 放不下就停，不跳过
    copy = dict(msg)
    copy["content"] = content
    kept.append(copy)
    total += len(content)
    if total >= max_chars:
        break
kept.reverse()
return kept
```

```python
# build_messages
items = list(history or [])
if max_history_chars is not None:
    items = trim_history(items, max_history_chars)
else:
    items = [dict(m) for m in items]
return [{"role": "system", "content": system_prompt}] + items + [{"role": "user", "content": task}]
```

## 常见坑

- 用 `messages[-k:]` 按条数截取：条数和长度不是一回事，一条长工具输出就能撑爆窗口，本练习要求按字符预算；
- 从最新往前遍历时忘了最后 `reverse()`，返回的顺序就倒过来了；
- 裁剪后忘记复制，后续循环往 `messages` 里追加工具消息时把调用方的 `history` 也改了；
- 最新一条超预算时直接返回 `[]` 或整条丢弃——模型连当前任务都看不到，更糟。

## 面试会怎么问（八股要点）

- **上下文由哪些部分组成？** 系统提示 + 历史 + 当前输入 + 工具定义/结果 + 记忆片段；工具定义也占 token，所以工具多时要按阶段裁剪。
- **对话很长时怎么管理？** 滑窗保留最近若干轮 + 按 token/字符预算裁剪；更复杂的做法是摘要压缩旧历史、把长期事实外置到记忆、按阶段换工具集。取舍在于：丢信息可能丢正确性，摘要本身也可能引入错误。
- **什么是上下文污染与腐烂？** 无关/错误信息进入窗口会干扰推理；上下文越长，模型对中间信息的利用率越差。所以「少而准」优于「多而全」。
- **省 token 的手段？** 裁剪历史、截断工具输出、精简工具 schema、Prompt Caching（保持系统提示与工具顺序稳定以命中缓存）、模型路由与最大输出限制。

## 对照 lank 源码

- `lank/agent/context.py`：lank 的上下文辅助函数；
- `lank/ai_client.py`：看历史裁剪、工具输出截断与 `llm_request` 事件里记录的上下文构成；
- `lank/agent/planner.py`、`lank/agent/toolset.py`：按阶段裁剪可用工具的思路——工具少而准，本身也是上下文工程。

## 一句话记住

**每次请求之前，把系统提示、裁剪后的历史和当前任务拼好；历史从最新往前保留，放不下就停，最新一条永远保留。**
