# 搭起项目骨架，先看清全貌

欢迎来到「从零搭建 mini-lank」。这一课不急着写复杂逻辑，先把两件事看明白：**我们要搭的这个框架长什么样**，以及**配置模块为什么是所有零件的地基**。

## 这一步做什么

- 看懂 mini-lank 的目录结构、模块分层和一次任务的完整调用链；
- 知道 15 步的搭建顺序为什么是「自底向上」的；
- 补全 `minilank/config.py` 里的 `load_config`，拿到一份所有模块都能安全读取的配置。

你可以这样理解：后面 14 步会往这个骨架里一块块填肉，而没有骨架，填进去的代码只是互不相干的片段。

## 先看框架：mini-lank 的全貌

```
mini-lank/
├── run.py                     # 入口脚本（骨架提供）
├── README.md
└── minilank/
    ├── __init__.py            # 包标记（骨架提供）
    ├── config.py              # ① 配置加载               ← 本步
    ├── types.py               # ② 决策契约（final / tool）
    ├── llm.py                 # LLM 边界 + MockLLM（骨架提供）
    ├── prompts.py             # 系统提示词（骨架提供）
    ├── context.py             # ③ 上下文装配与历史裁剪
    ├── memory.py              # ⑥ 记忆加权检索
    ├── kb.py                  # ⑦ RAG 切块与检索
    ├── resilience.py          # ⑪ 重试与三态熔断
    ├── eval.py                # ⑭ 离线评测
    ├── tools/
    │   ├── __init__.py        # ④ 参数校验 + 工具注册表 + 审批
    │   ├── errors.py          # ToolError（骨架提供）
    │   └── builtin.py         # ⑤ 计算器 + 文件读写 + 路径沙箱
    ├── agent/
    │   ├── __init__.py
    │   ├── trace.py           # ⑧ 事件流记录与汇总
    │   ├── budget.py          # ⑨ token / 时间 / 工具次数预算
    │   ├── checkpoint.py      # ⑩ 断点恢复预处理
    │   └── loop.py            # ⑫ 核心循环（发动机）
    └── cli.py                 # ⑬ 装配入口 build_agent + main
```

对应到 5 个搭建阶段，顺序不是按「知识点」排的，而是按**依赖关系**排的——被依赖的模块先写，最后再装配：

| 阶段 | 步骤 | 产出 |
|---|---|---|
| 一、先立骨架 | 1–2 | `config.py`、`types.py`：定下配置与数据契约 |
| 二、上下文与工具 | 3–5 | `context.py`、`tools/__init__.py`、`tools/builtin.py` |
| 三、记忆与知识 | 6–7 | `memory.py`、`kb.py` |
| 四、可靠性与可观测 | 8–11 | `trace.py`、`budget.py`、`checkpoint.py`、`resilience.py` |
| 五、装上大脑，交付项目 | 12–15 | `loop.py`、`cli.py`、`eval.py` + 收尾 |

## 一次任务是怎么跑起来的

把整个框架想成一条流水线，右边是每个环节对应的文件：

```
run.py
  └─ cli.main(argv)                          [cli.py     ⑬]
       └─ build_agent(llm)                   [cli.py     ⑬]
            ├─ load_config()                 [config.py  ①]
            ├─ ToolRegistry(approval=...)    [tools/__init__.py ④]
            │    └─ register_builtin_tools() [tools/builtin.py  ⑤]
            │         ├─ calculator
            │         ├─ read_file  ── safe_path() 路径沙箱
            │         └─ write_file ── 需要审批
            └─ TraceRecorder()               [agent/trace.py ⑧]
       └─ agent.run(task)                    [agent/loop.py ⑫]
            ├─ build_system_prompt()         [prompts.py 骨架]
            ├─ build_messages()              [context.py ③]
            ├─ RunBudget.check()             [agent/budget.py ⑨]
            ├─ llm.complete(messages, tools) [llm.py 骨架，MockLLM 离线]
            ├─ normalize_decision(raw)       [types.py ②]
            └─ registry.execute(name, args)  [tools/__init__.py ④]
                 └─ 观察字符串回填进 messages，进入下一轮
```

另外几个模块不在主链路上，但随时可以被插进来：

- `memory.py` 负责把「最值得记住的几条」拼成 `memory_block` 交给循环；
- `kb.py` 负责从知识块里检索出带分数的证据（给出 `top_k` 命中，没命中就拒答）；
- `resilience.py` 包在模型调用外面（重试 / 熔断），`checkpoint.py` 负责任务暂停后的续跑计算；
- `eval.py` 用固定任务集 + 断言反复运行整条链路，给出通过率报告。

**测试怎么跑？** 教学环境里不需要你手动给每个模块写测试脚本：每一步都配了隐藏测试。你在页面里补全目标文件、点「运行测试」，系统会把整个项目组装到临时目录并直接导入你的模块执行断言——就像真实项目里先写好验收测试，再按测试把代码写出来。

## 动手：配置模块 `minilank/config.py`

配置模块短，但它是所有模块的入口参数来源。`load_config(overrides=None, env=None)` 的合并优先级是：

```
DEFAULTS（内置默认值）  ←  env（环境变量）  ←  overrides（调用方显式传入）
```

后合并的覆盖先合并的。规则都在 starter 的 docstring 和页面题面里，实现时注意四件事：

1. **不要改 `DEFAULTS`**：先 `cfg = dict(DEFAULTS)` 拷贝一份；
2. **只认 `ENV_KEYS` 里的环境变量**，其他变量忽略；`env=None` 时**不读真实环境**（只认传进来的字典，测试才能稳定）；
3. **整数转换要防 `bool`**：Python 里 `int(True) == 1`，所以先判断 `isinstance(value, bool)`；转不成整数、负数都抛 `ValueError`；
4. **`overrides` 的键必须都在 `DEFAULTS` 里**，拼错的配置项要尽早报错，而不是悄悄忽略；`approval` 只能是 `auto / confirm / deny`。

```python
cfg = load_config(overrides={"workspace": "./ws"})
cfg["approval"]      # "auto"
cfg["max_steps"]     # 5
cfg["workspace"]     # "./ws"
```

这几个字段后面都会派上用场：`approval` 决定写文件要不要人工确认，`workspace` 是文件工具的沙箱根目录，`max_steps` 与 `max_history_chars` 是循环与上下文的护栏。

## 常见坑

- `cfg = DEFAULTS` 直接赋值而不是拷贝：后续修改会污染全局默认值，隐藏测试会检查；
- `overrides={"max_steps": "3"}` 这类字符串整数要能转成 `int`，但 `True` 和负数必须被拒绝；
- 把 `approval` 校验遗漏，导致非法审批模式一路传到工具层。

## 面试会怎么问（八股要点）

- **Agent 由哪些部分组成？** 模型（大脑）+ 控制循环（决定何时调用、何时停）+ 工具（手脚）+ 记忆/上下文（工作台）。对应到 mini-lank：`llm.py`、`agent/loop.py`、`tools/`、`context.py + memory.py`。
- **Workflow 和 Agent 的区别？** 问一句「谁决定下一步」：流程写死的是 Workflow，模型根据上下文决定下一步的是 Agent。能用固定流程解决的任务不要 Agent 化——成本、延迟、可测性都更差。
- **规划本质上是哪三件事？** 目标是什么（拆成什么步骤）、先做什么后做什么（依赖与顺序）、怎么算做完（验收标准）。

## 对照 lank 源码

- `lank/config.py`：lank 里同样有默认配置、环境变量与用户配置合并，以及各模块读取配置的 helper；先读它的默认值表，再看 mini-lank 的 `DEFAULTS` 就很容易理解；
- `lank/cli.py` 与 `lank/__main__.py`：命令如何解析、如何装配到 runner 上；mini-lank 的 `cli.py` 是它的极简版；
- `lank/agent/loop.py`：看 `run_task` 怎样接收配置、预算与交互回调，理解「配置在入口处定下来，向内传递」。

## 一句话记住

**先定骨架和数据契约，再按依赖顺序往里填代码**——这样每一步写出来的模块，都能立刻接在已经验收过的模块上。
