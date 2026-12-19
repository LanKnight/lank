# 内置工具与路径沙箱：算得对，也写不出去

注册表已经能管理工具了，现在往里面放三个真正能用的工具：`calculator`、`read_file`、`write_file`，并且保证模型**写得进工作区、写不出工作区**。

## 这一步做什么

- 补全 `minilank/tools/builtin.py`：
  - `safe_path(workspace, rel_path)`：把模型给的相对路径限制在工作区内；
  - `calculator(expression)`：不依赖 `eval` 的安全四则运算；
  - `register_builtin_tools(registry, workspace)`：把三个工具注册进注册表（`write_file` 需要审批）。

## 在框架里的位置

```
cli.build_agent()
  ├─ ToolRegistry(approval=config["approval"], confirm=confirm)
  └─ register_builtin_tools(registry, config["workspace"])   ← 本步
        ├─ calculator(expression)          只读，无需审批
        ├─ read_file(path)    → safe_path → open(..., "r")  只读，无需审批
        └─ write_file(path, content) → safe_path → 建目录 → 写文件   needs_approval=True
```

三个工具都只通过 `registry.register(...)` 暴露，循环侧不需要认识它们。写文件时 `ToolRegistry.execute` 会先问审批策略，因此**沙箱与审批共同构成文件操作的边界**。

## 核心知识一：工作区沙箱为什么难写对

模型可能给出这些路径：`../../etc/passwd`、`C:/Windows/win.ini`、`/etc/passwd`、`\\server\share\x`、`sub/../ok.txt`、`link/secret.txt`（工作区里指向外面的符号链接）。如果只用字符串前缀判断（`target.startswith(workspace)`），`/tmp/ws-evil` 会骗过 `/tmp/ws` 的前缀检查；如果不解析符号链接，链接也能带你出去。

正确做法分三步：

1. **规范化根目录**：`root = os.path.realpath(workspace)`；
2. **拒绝明显非法输入**：空 / 纯空白、`os.path.isabs(raw)`、盘符开头 `^[A-Za-z]:`、以 `\` 开头的 UNC 路径；
3. **规范化目标并判断包含关系**：`target = os.path.realpath(os.path.join(root, raw))`，再用 `os.path.commonpath([root, target]) == root`。

`commonpath` 按路径段比较，`/tmp/ws` 与 `/tmp/ws-evil` 的公共前缀是 `/tmp`，所以不会被误判为包含；`realpath` 会把 `..` 和符号链接都展开，因此 `sub/../ok.txt` 合法，而指向工作区外的符号链接会被拦下。

## 核心知识二：为什么不能用 `eval` 做计算器

`eval("__import__('os').system('...')")` 能执行任意代码。即使加「字符白名单」，也容易有绕过。安全做法是用 `ast.parse(expression, mode="eval")` 得到语法树，**只允许四类节点**：

- `ast.Expression`：入口包装；
- `ast.Constant`：且必须是 `int` / `float` 且不是 `bool`（`True + 1` 也要拒绝）；
- `ast.BinOp`：运算符在白名单 `+ - * / // % **` 内，递归计算左右子树；`**` 在真正计算前检查指数绝对值 `<= 20`（否则 `9 ** 9 ** 9` 能把进程算卡死）；除零统一转成 `ValueError`；
- `ast.UnaryOp`：一元 `+ / -`。

其他任何节点（名字 `Name`、调用 `Call`、属性 `Attribute`、字符串、列表……）直接 `ValueError`。再加上表达式必须是非空字符串、长度不超过 100（解析前先 `strip()`，否则带前导空格的表达式会被当成缩进错误）。

## 动手之前：接口与规则

### `safe_path(workspace, rel_path)`

- 拒绝空 / 空白、绝对路径、盘符路径（`C:/...`、`C://...`）、以 `\` 开头的路径 → `ValueError`；
- 合法时返回 `os.path.realpath(os.path.join(root, rel_path))`；越出工作区 → `ValueError`。

### `calculator(expression)`

- 支持 `+ - * / // % **`、括号、一元正负；返回 `int` 或 `float`；
- 非字符串、空白、长度 > 100、语法错误、非法节点、除零、指数绝对值 > 20 → `ValueError`。

### `register_builtin_tools(registry, workspace)`

| 工具名 | 参数（全部 string 且必填） | 审批 | 行为 |
|---|---|---|---|
| `calculator` | `expression` | 否 | 调用 `calculator(expression)`，注册表返回 `str(结果)` |
| `read_file` | `path` | 否 | `safe_path` 解析；文件不存在抛 `ToolError("not_found", ..., hint=...)`；成功返回文件文本 |
| `write_file` | `path`, `content` | 是（`needs_approval=True, readonly=False`） | `safe_path` 解析；自动创建父目录；写 UTF-8 文本；返回 `"written: <path> (<n> chars)"` |

三个工具都要注册参数 schema，注册顺序建议与上表一致（隐藏测试按 `["calculator", "read_file", "write_file"]` 检查）。

## 实现思路

```python
def register_builtin_tools(registry, workspace):
    root = str(workspace)

    def read_file(path):
        target = safe_path(root, path)
        if not os.path.isfile(target):
            raise ToolError("not_found", "文件不存在: %s" % path, hint="确认工作区里的相对路径")
        with open(target, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()

    def write_file(path, content):
        target = safe_path(root, path)
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(content)
        return "written: %s (%d chars)" % (path, len(content))

    registry.register("calculator", calculator, "计算四则运算表达式",
                      {"expression": {"type": "string", "required": True}}, readonly=True)
    registry.register("read_file", read_file, "读取工作区内的文本文件",
                      {"path": {"type": "string", "required": True}}, readonly=True)
    registry.register("write_file", write_file, "把文本写入工作区文件（需要审批）",
                      {"path": {"type": "string", "required": True},
                       "content": {"type": "string", "required": True}},
                      needs_approval=True, readonly=False)
```

## 常见坑

- 用字符串 `startswith` 判断越界：兄弟目录 `/tmp/ws-evil` 会漏网；
- 先 `os.path.join` 再判断却没 `realpath`：`..` 和符号链接能逃出沙箱；
- `calculator` 里把 `ast.Pow` 的指数检查放到计算之后：`9 ** 9 ** 9` 已经算卡了；
- 捕获 `ZeroDivisionError` 之外还忘了 `0.0 ** -1` 也会抛除零；
- `write_file` 没建父目录导致 `FileNotFoundError`；`write_file` 忘记 `needs_approval=True`，于是审批策略形同虚设；
- 对 `read_file` 的越界错误直接让异常抛出——这里 `safe_path` 抛 `ValueError` 是对的，注册表会把它变成 `"error:ValueError: ..."` 观察回给模型。

## 面试会怎么问（八股要点）

- **Agent 安全要考虑哪些层次？** 模型层（系统提示、把外部内容标记为不可信数据而非指令）、工具层（schema 校验、审批 fail-closed、只读/幂等、沙箱、命令白名单校验 shell 元字符）、执行环境层（低权限用户、容器/沙箱隔离 shell、网络与文件系统限制）、数据层（RAG 引用来源、敏感信息过滤）。还应主动说明：字符串级沙箱挡不住 shell 级绕过，必须靠 OS / 容器兜底。
- **直接注入与间接注入？** 用户直接输入恶意指令是直接注入；工具返回、网页、RAG 文档里夹带指令是间接注入（间接更难防，因为模型会把它当资料）。防范：权限最小化、外部内容加不可信标记并转义、审批、不把外部内容直接拼进高权限提示词、检索与执行分离。
- **确认门为什么必须 fail-closed？** 确认缺失、回调异常、超时都视为拒绝，宁可多问一次也不能默认执行写操作。

## 对照 lank 源码

- `lank/tools/file_ops.py`：`_resolve_path` 的工作区沙箱（`realpath` + 公共路径判断）、`workspace_sandbox` 配置与越界事件；
- `lank/tools/cmd_exec.py`：命令白名单与元字符校验，理解「白名单也要检查剩余参数」；
- `lank/agent/untrusted.py`：把工具输出包在 `<untrusted_tool_output>` 里并转义，防止工具结果被当成指令；
- `lank/agent/interaction.py`：审批回调（Callback / Auto / Queued）与拒绝语义。

## 一句话记住

**工具层两道门：门前用 schema 和审批决定「要不要做」，门后用 realpath + commonpath 保证「只能在工作区里做」；计算器用 AST，永远不用 eval。**
