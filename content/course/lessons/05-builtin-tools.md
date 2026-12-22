# 内置工具与路径沙箱：算得对，也写不出去

> 第 5 步：实现 `minilank/tools/builtin.py`——安全计算器、`read_file`、`write_file` 和路径沙箱。

## 这一步做什么

- `safe_path(workspace, rel_path)`：把所有路径限制在工作区内；
- `calculator(expression)`：用 AST 做安全四则运算，绝不 `eval`；
- `register_builtin_tools(registry, workspace)`：把三个工具注册进上一步的 `ToolRegistry`。

## 两个核心知识

**路径沙箱为什么不能只用 `startswith`**：`/tmp/ws-evil/x` 以 `/tmp/ws` 开头，但它不是工作区里的文件。正确做法是先 `realpath`（展开 `..` 与符号链接），再用 `os.path.commonpath([root, target]) == root` 判断。

**计算器为什么不能用 `eval`**：`eval("__import__('os').system('...')")` 等于把整个 Python 交给模型。改用 `ast.parse(..., mode="eval")`，只遍历白名单节点（数字常量、四则运算、一元正负）。

## 规则速查

`safe_path(workspace, rel_path)`

| 情况 | 结果 |
|---|---|
| 空/纯空白、绝对路径、`C:/...` 盘符、`\` 开头 UNC | `ValueError` |
| `..` 未越界（如 `sub/../ok.txt`） | 允许，返回规范化路径 |
| 越界（`../outside.txt`、兄弟目录、符号链接指向外面） | `ValueError` |
| 合法 | 返回 `realpath(join(root, rel_path))` |

`calculator(expression)`：允许数字常量、`+ - * / // % **`、括号、一元正负；表达式为非空字符串且长度 ≤ 100；`**` 指数绝对值 ≤ 20；其他一切（名字、调用、字符串、除零、语法错误）→ `ValueError`。

`register_builtin_tools(registry, workspace)` 按顺序注册：

| 工具名 | 参数（string 必填） | 说明 |
|---|---|---|
| `calculator` | `expression` | 只读，不审批 |
| `read_file` | `path` | 只读，不审批；不存在抛 `ToolError("not_found", ...)`，返回文本 |
| `write_file` | `path`, `content` | `needs_approval=True`、`readonly=False`；自动建父目录，写 UTF-8，返回 `"written: <path> (<n> chars)"` |

## 一步步写

### 1. safe_path

```python
root = os.path.realpath(str(workspace))
raw = str(rel_path or "")
if not raw.strip():
    raise ValueError("路径为空")
if os.path.isabs(raw) or re.match(r"^[A-Za-z]:", raw) or raw.startswith("\\"):
    raise ValueError("不允许绝对路径、盘符或 UNC 路径")
target = os.path.realpath(os.path.join(root, raw))
try:
    inside = os.path.commonpath([root, target]) == root
except ValueError:
    inside = False
if not inside:
    raise ValueError("路径越出工作区")
return target
```

### 2. calculator

1. 校验输入：不是字符串 / 空白 / 长度 > 100 → `ValueError`
2. `tree = ast.parse(expression.strip(), mode="eval")`（`SyntaxError` 转 `ValueError`）
3. 递归函数 `ev(node)`，只处理 4 类节点：
   - `Expression` → `return ev(node.body)`
   - `Constant` → 只接受数字（排除 `bool`），否则 `ValueError`
   - `BinOp` → `type(node.op) in _BIN_OPS` 才允许；先递归算左右；`Pow` 先检查 `abs(right) <= 20`；`try` 包住计算，把 `ZeroDivisionError` 转 `ValueError`
   - `UnaryOp` → `type(node.op) in _UNARY_OPS` 才允许
   - 其他节点（名字、调用、属性、字符串…）→ `ValueError`
4. `return ev(tree)`

### 3. register_builtin_tools

1. 在函数里定义两个闭包函数：
   - `read_file(path)`：`safe_path(root, path)` → 不是文件就 `raise ToolError("not_found", "文件不存在: %s" % path, hint="确认工作区里的相对路径")` → 读取 UTF-8 文本返回
   - `write_file(path, content)`：`safe_path` → `os.makedirs(parent, exist_ok=True)` → 写 UTF-8 → 返回 `"written: %s (%d chars)" % (path, len(content))`
2. `registry.register(...)` 三次，schema 形如 `{"expression": {"type": "string", "required": True}}`

## 易错点

- 用 `startswith` 判断包含关系：兄弟目录会误判，必须用 `commonpath`。
- `ast.Pow` 不检查指数：`9 ** 9 ** 9` 会算到卡死。
- `calculator` 的 `Constant` 忘了排除 `bool`：`True + 1` 会被算成 2。
- 除零 `ZeroDivisionError` 没转成 `ValueError`：测试要求统一 `ValueError`。
- `read_file` 遇到目录 / 不存在的文件：必须先判断 `os.path.isfile` 再抛 `ToolError("not_found", ...)`。

## 一句话记住

**所有文件路径先 realpath 再 commonpath；所有表达式先 parse 再白名单求值。**
