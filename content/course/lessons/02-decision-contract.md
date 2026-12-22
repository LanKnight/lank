# 定下模型决策契约：final 还是 tool

> 第 2 步：在进入循环之前，把模型五花八门的返回统一成两种干净的决策。

## 这一步做什么

- 设计「决策契约」：模型只能给出 **final** 或 **tool** 两种决策；
- 补全 `minilank/types.py` 的 `normalize_decision(raw)`，把原始 dict 规范化并校验。

## 为什么需要这一层

模型可能返回 `{"final": "答案"}`，也可能返回 `{"tool": "calculator", "args": {...}, "usage": {...}}`。如果循环直接信任原始字典，就要到处写 `if "final" in raw`、处理缺 `args`、处理 `tool` 不是字符串……

把这些规则收口到一个函数，循环只认两种结构：

```python
{"kind": "final", "answer": "..."}
{"kind": "tool",  "name": "...", "args": {...}}
```

这就是**契约**：入口负责把脏数据挡在循环之外。

## 规则速查

| `raw` | 结果 |
|---|---|
| 有 `"final"` 键（值是 `""` 或 `None` 也算） | `{"kind": "final", "answer": "" if 值是 None else str(值)}` |
| 有 `"tool"` 键 | `{"kind": "tool", "name": name.strip(), "args": dict(args 或 {})}` |
| 同时有 `"final"` 和 `"tool"` | **final 优先** |
| 其他（不是 dict、空字典、tool 空串、args 不是 dict…） | `raise ValueError` |

## 一步步写

1. **挡掉非字典**：`if not isinstance(raw, dict): raise ValueError(...)`
2. **final 分支**（放前面，final 优先）：
   ```python
   if "final" in raw:
       value = raw["final"]
       return {"kind": "final", "answer": "" if value is None else str(value)}
   ```
3. **tool 分支**：
   ```python
   if "tool" in raw:
       name = raw["tool"]
       if not isinstance(name, str) or not name.strip():
           raise ValueError("工具名必须是非空字符串")
       args = raw.get("args")
       if args is None:
           args = {}
       if not isinstance(args, dict):
           raise ValueError("工具参数 args 必须是字典")
       return {"kind": "tool", "name": name.strip(), "args": dict(args)}
   ```
4. **两个键都没有**：`raise ValueError("模型决策既没有 final 也没有 tool")`

## 小例子

```python
normalize_decision({"final": None})                    # {"kind": "final", "answer": ""}
normalize_decision({"tool": " calculator ", "args": {"expression": "1+1"}})
# {"kind": "tool", "name": "calculator", "args": {"expression": "1+1"}}
normalize_decision({"final": "ok", "tool": "ping"})    # final 优先
```

## 易错点

- 用 `raw.get("final")` 判断而不是 `"final" in raw`：`{"final": ""}` 是合法的最终回答，不能当成「没有」。
- 返回的 `args` 直接引用 `raw["args"]`：要 `dict(args)` 复制，循环里改参数时才不会改到原始数据。
- 返回前忘了 `.strip()`：`" calculator "` 要变成 `"calculator"`。
- `tool` 是 `None` / 数字时也当成合法名字：必须 `isinstance(name, str)`。

## 一句话记住

**入口把脏数据挡在循环外，循环只认两种干净的决策。**
