# 搭起项目骨架，先看清全貌

> 第 1 步：先认识 mini-lank 的整体结构，再写出第一块地基——配置模块 `minilank/config.py`。

## 这一步做什么

- 看懂 mini-lank 的目录分层和一次任务的调用链；
- 知道 15 步为什么按「自底向上」的顺序搭；
- 补全 `load_config(overrides=None, env=None)`：一份所有模块都能安全读取的配置。

## 项目全貌（先花 30 秒看一遍）

```text
mini-lank/
├── run.py                 # 命令行入口（骨架提供）
└── minilank/
    ├── config.py          # ① 配置             ← 本步
    ├── types.py           # ② 决策契约（final / tool）
    ├── context.py         # ③ 上下文装配与历史裁剪
    ├── tools/
    │   ├── __init__.py    # ④ 参数校验 + 工具注册表 + 审批
    │   ├── errors.py      # ToolError（骨架提供）
    │   └── builtin.py     # ⑤ 计算器 + 读写文件 + 路径沙箱
    ├── memory.py          # ⑥ 记忆加权检索
    ├── kb.py              # ⑦ RAG 切块与检索
    ├── agent/
    │   ├── trace.py       # ⑧ 事件流记录与汇总
    │   ├── budget.py      # ⑨ token / 时间 / 工具次数预算
    │   ├── checkpoint.py  # ⑩ 断点恢复预处理
    │   └── loop.py        # ⑫ 核心循环（发动机）
    ├── resilience.py      # ⑪ 重试与三态熔断
    ├── cli.py             # ⑬ 装配入口
    ├── eval.py            # ⑭ 离线评测
    ├── llm.py             # 模型边界 + MockLLM（骨架提供）
    └── prompts.py         # 系统提示词（骨架提供）
```

搭建顺序按**依赖**排：先骨架与配置 → 上下文与工具 → 记忆与知识 → 可靠性与可观测 → 核心循环与装配（也就是首页的 5 个阶段、共 15 步）。

一次任务的主链路：

```text
run.py → cli.main → build_agent（读配置、建工具注册表、建轨迹记录器）
       → agent.run(task) → loop.run_agent：
           预算检查 → llm.complete → normalize_decision
           → 调工具（registry.execute）→ 观察回填 messages → 下一轮
           → final 回答
```

## 规则速查：`load_config(overrides=None, env=None)`

合并优先级：`DEFAULTS` ← `env` ← `overrides`

| 项目 | 要求 |
|---|---|
| 返回值 | 全新的 `dict`，**不能修改 `DEFAULTS`** |
| `env` | 只认 `ENV_KEYS` 里的 4 个变量，其他忽略；`env=None` 时**不读**环境变量（不要碰 `os.environ`） |
| `overrides` | 必须是 `dict`；键必须在 `DEFAULTS` 里；否则 `ValueError` |
| 整数字段 | `INT_KEYS` 的 6 个字段转成非负 `int`；`bool`、负数、转不成整数都 `ValueError` |
| `approval` | 只能是 `auto` / `confirm` / `deny`，否则 `ValueError` |

## 一步步写（starter 已写好第 1 步）

1. **拷贝默认值**（已给出，不要直接 `cfg = DEFAULTS`）
   ```python
   cfg = dict(DEFAULTS)
   ```
2. **合入环境变量**（只在 `env is not None` 时）
   ```python
   if env is not None:
       for env_key, key in ENV_KEYS.items():
           if env_key in env:
               cfg[key] = env[env_key]
   ```
3. **校验并合入 overrides**
   ```python
   if overrides is not None:
       if not isinstance(overrides, dict):
           raise ValueError("overrides 必须是字典")
       for key in overrides:
           if key not in DEFAULTS:
               raise ValueError("未知配置项: %s" % key)
       cfg.update(overrides)
   ```
4. **统一校验**（env 和 overrides 的值都走这里）
   ```python
   for key in INT_KEYS:
       value = cfg[key]
       if isinstance(value, bool):
           raise ValueError("配置项 %s 需要整数" % key)
       try:
           cfg[key] = int(value)
       except (TypeError, ValueError):
           raise ValueError("配置项 %s 需要整数: %r" % (key, value))
       if cfg[key] < 0:
           raise ValueError("配置项 %s 不能为负数" % key)
   if cfg["approval"] not in APPROVAL_MODES:
       raise ValueError("approval 必须是 auto/confirm/deny")
   ```
5. **`return cfg`，并删掉 starter 末尾占位的那行 `raise NotImplementedError`**，然后点「运行测试」。

## 小例子

```python
load_config(overrides={"workspace": "ws"})["workspace"]      # "ws"
load_config(overrides={"max_steps": "3"}, env={"MINILANK_MAX_STEPS": "9"})["max_steps"]  # 3：overrides 覆盖 env
load_config(overrides={"approval": "yolo"})                  # ValueError
```

## 易错点

- 忘了 `dict(DEFAULTS)` 复制：改了 `cfg` 就污染全局默认值，测试会查。
- 忘了挡 `bool`：Python 里 `int(True) == 1`，转 int 前先判断 `isinstance(value, bool)`。
- 只校验 overrides：env 里的 `MINILANK_MAX_STEPS`、`MINILANK_APPROVAL` 同样要转 int / 校验。
- `env=None` 时去读 `os.environ`：`env=None` 要直接跳过第 2 步。

## 一句话记住

**先搭骨架、定契约，再按依赖顺序往里填代码——每一步都接在验收过的模块上。**
