# mini-lank

跟着 lank 的框架，从骨架开始一块块补全代码的最小 Agent 项目。

## 运行

```bash
python run.py --demo          # 离线演示：计算 2+3*4 → 写入 notes/result.txt → 读回 → 回答
python run.py "你的任务" --demo --workspace ./demo_workspace
```

`--demo` 使用 `MockLLM` 按脚本返回决策，不联网、不依赖第三方库，方便离线验证整条链路。

## 目录

```
mini-lank/
├── run.py                     # 入口
├── README.md
└── minilank/
    ├── __init__.py
    ├── config.py              # 配置加载（默认值 ← 环境变量 ← overrides）
    ├── types.py               # 模型决策的规范化格式
    ├── llm.py                 # LLM 边界 + MockLLM（骨架已提供）
    ├── prompts.py             # 系统提示词（骨架已提供）
    ├── context.py             # 上下文装配 + 历史裁剪
    ├── memory.py              # 记忆加权检索
    ├── kb.py                  # RAG 切块 + 检索
    ├── resilience.py          # 重试 + 熔断
    ├── eval.py                # 固定任务集评测
    ├── tools/
    │   ├── __init__.py        # 参数校验 + 工具注册表 + 审批/错误处理
    │   ├── errors.py          # ToolError（骨架已提供）
    │   └── builtin.py         # 计算器 + 工作区文件读写 + 路径沙箱
    ├── agent/
    │   ├── __init__.py
    │   ├── trace.py           # 事件流记录与汇总
    │   ├── budget.py          # token / 时间 / 工具次数预算
    │   ├── checkpoint.py      # 断点恢复预处理
    │   └── loop.py            # ReAct 核心循环（装配上下文、工具、预算、轨迹）
    └── cli.py                 # 装配入口：build_agent + main
```
