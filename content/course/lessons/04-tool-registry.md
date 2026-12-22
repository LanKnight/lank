# 工具注册表：让模型的手脚安全落地

> 第 4 步：实现 `minilank/tools/__init__.py`——参数校验、工具注册表和审批执行。

## 这一步做什么

- `validate_arguments(schema, arguments)`：按字段表检查参数，返回错误信息列表；
- `ToolRegistry`：注册工具、给模型生成工具清单、校验参数、审批、执行，把结果/错误变成观察字符串。

## 流程图

```text
execute(name, args)
  ├─ 没注册过？        → "error:unknown_tool: <name>"
  ├─ 参数不合法？      → "error:invalid_arguments: ..."
  ├─ 需要审批未通过？  → "error:denied: <name>"（不调用工具）
  └─ 调用 func(**args)
       ├─ 成功          → str(结果)
       ├─ ToolError     → exc.to_observation()   （如 error:not_found: 文件不存在（提示：...））
       └─ 其他异常      → "error:<异常类名>: <消息>"
```

核心原则：**execute 永远不抛异常**，所有失败都变成模型能读懂的观察字符串，回填给它自己修正。

## 规则速查

`validate_arguments(schema, arguments)`

| 检查 | 要求 |
|---|---|
| schema 格式 | `{"path": {"type": "string", "required": True}}` |
| 类型 | `string / integer / number / boolean / array / object` |
| bool 陷阱 | **`bool` 不算 `integer` / `number`** |
| 必填缺失 | 追加一条包含字段名的错误 |
| 多余字段 | 传了 schema 没声明的字段 → 也报错（带字段名） |
| `arguments=None` | 按 `{}` 处理 |
| 返回值 | 错误字符串列表，合法时 `[]` |

`ToolRegistry`

| 方法 | 要点 |
|---|---|
| `__init__(approval="auto", confirm=None)` | `approval` 只能是 `auto / confirm / deny`，否则 `ValueError` |
| `register(name, func, description="", schema=None, *, needs_approval=False, readonly=True)` | 名字非空不重复、`func` 可调用，否则 `ValueError` |
| `schema()` | 按注册顺序返回 `[{"name", "description", "parameters"}]`，`parameters` 是副本 |
| `get(name)` | 返回原始函数，没有返回 `None` |
| `execute(name, args)` | 按上面的流程图处理；`args=None` 当 `{}` |

审批规则（只对 `needs_approval=True` 的工具检查）：

- `auto` → 放行；`deny` → 拒绝；`confirm` → 调用 `confirm(name, args)`，返回 `True` 才放行，`confirm` 为 `None` 按拒绝处理（fail-closed）。

## 一步步写

### 1. validate_arguments

1. 准备类型表（注意 `integer` / `number` 排除 `bool`）：
   ```python
   _TYPE_CHECKS = {
       "string": lambda v: isinstance(v, str),
       "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
       "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
       "boolean": lambda v: isinstance(v, bool),
       "array": lambda v: isinstance(v, list),
       "object": lambda v: isinstance(v, dict),
   }
   ```
2. 遍历 schema 与 arguments 收集错误（每条带上字段名），返回列表。

### 2. ToolRegistry

1. `__init__`：校验 `approval`，保存 `self.approval`、`self.confirm`、`self._tools = {}`
2. `register`：校验 name / 重名 / func，把 `{name, func, description, schema, needs_approval, readonly}` 存进 `self._tools[name]`
3. `schema` / `get`：按注册顺序输出副本 / 查原始函数
4. `execute`：按流程图顺序处理：
   ```python
   if tool is None:
       return "error:unknown_tool: %s" % name
   # args 检查 → validate_arguments → 审批 → try 调用
   try:
       return str(tool["func"](**arguments))
   except ToolError as exc:
       return exc.to_observation()
   except Exception as exc:
       return "error:%s: %s" % (type(exc).__name__, exc)
   ```
   审批逻辑可以单独写成一个小函数：不需要审批 → `True`；`auto` → `True`；`deny` → `False`；`confirm is None` → `False`；否则 `bool(self.confirm(name, args))`（用 `try/except` 包住，异常按拒绝）。

## 易错点

- 忘了 `bool` 是 `int` 的子类：`True` 会通过 `isinstance(v, int)`。
- `schema()` 直接返回内部 `schema` 引用：调用方一改，注册表也变了——要 `dict(...)` 复制。
- 未知工具、参数错误、被拒绝时把工具名/字段名写漏：这些信息是模型修正下一次调用的依据。
- `confirm` 回调抛异常时让异常冒出去：违反「execute 永远不抛异常」，按拒绝处理。

## 一句话记住

**工具是手脚，注册表是关卡：先校验、再审批、最后执行，错误全部变成观察回传。**
