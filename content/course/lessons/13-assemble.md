# 装配入口：把零件装成能跑的项目

核心循环写完了，但它还不能单独工作——需要有人读配置、建工具注册表、挂轨迹记录器，再把它们交给循环。这一课写 `minilank/cli.py`，把 mini-lank 真正跑起来。

## 这一步做什么

- 补全 `build_agent(llm, *, overrides=None, env=None, confirm=None, trace=None)`：组装 `config / registry / trace / run`；
- 补全 `main(argv=None)`：解析命令行参数，用离线 `MockLLM` 跑一次 demo，打印结果与轨迹摘要；
- 用隐藏测试验证端到端流程：`calculator → write_file → read_file → final`，以及审批拒绝、confirm 回调等路径。

## 在框架里的位置

`cli.py` 是整个项目的「总装车间」：

```
run.py
  └─ cli.main(["‑‑demo", "--workspace", "demo_workspace"])
       ├─ demo_llm() → MockLLM([calculator, write_file, read_file, final])
       └─ build_agent(llm, overrides={"workspace": ..., "approval": ...})   ← 本步
            ├─ config   = load_config(overrides, env)            [config.py ①]
            ├─ registry = ToolRegistry(approval=config["approval"], confirm=confirm)
            │             ＋ register_builtin_tools(registry, config["workspace"])  [tools ④⑤]
            ├─ trace    = trace or TraceRecorder()               [agent/trace.py ⑧]
            └─ run(task, memory_block="", budget=None)
                  └─ run_agent(task, llm, registry,
                               max_steps=config["max_steps"],
                               max_history_chars=config["max_history_chars"],
                               memory_block=memory_block, trace=trace, budget=budget)  [agent/loop.py ⑫]
```

返回的 `run` 是一个闭包：它已经把 `llm / registry / config / trace` 绑定好，调用方（`main` 或测试、评测）只需要给任务和可选的 `memory_block`、预算。

## 为什么要用依赖注入

看 `build_agent` 的签名：`llm`、`confirm`、`trace`、`overrides`、`env` 全部从外面传入。这样做的好处：

- **可测试**：隐藏测试传 `MockLLM` 脚本 + 临时工作区，就能在离线环境验证写文件、审批拒绝、confirm 回调、端到端流程；
- **可替换**：把 `MockLLM` 换成真实模型适配器（在 `complete()` 里包上重试与熔断），其余代码不动；
- **可隔离**：确认回调由调用方提供——命令行可以接终端 prompt，网页可以接前端弹窗，测试可以接一个记录调用的 lambda。

这就是「核心逻辑不直接 new 依赖」的价值：装配集中在一个函数里，其余模块全部面向接口。

## 动手之前：接口与规则

### `build_agent(llm, *, overrides=None, env=None, confirm=None, trace=None)`

返回 `{"config", "registry", "trace", "run"}`：

- `config = load_config(overrides, env)`；
- `registry = ToolRegistry(approval=config["approval"], confirm=confirm)`，再调用 `register_builtin_tools(registry, config["workspace"])`；
- `trace` 使用传入对象，`None` 则新建 `TraceRecorder()`；
- `run(task, memory_block="", budget=None)` 调用 `run_agent` 并透传：
  `task, llm, registry, max_steps=config["max_steps"], max_history_chars=config["max_history_chars"], memory_block=memory_block, trace=trace, budget=budget`。
- 注意返回的 `trace` 必须是实际使用的那一个（测试会检查 `agent["trace"] is tr`，并读 `tr.summary()`）。

### `main(argv=None)`

命令行：`python run.py --demo [--workspace DIR] [--approval auto|confirm|deny] [task]`

- 位置参数 `task`（`nargs="?"`，缺省 `DEMO_TASK`）；`--demo` 开关（使用 `demo_llm()`）；`--workspace` 默认 `"demo_workspace"`；`--approval` 默认 `"auto"`，只接受 `auto / confirm / deny`；
- 用 `overrides={"workspace": args.workspace, "approval": args.approval}` 装配 `demo_llm()` 并运行一次；
- 打印状态、回答、步数/工具调用、轨迹摘要（至少要把 `status`、`answer`、`steps`、`tool_calls` 和 `trace.summary()` 输出出来）；
- `status == "done"` 返回 `0`，否则返回 `1`。

starter 里已经给出了 `DEMO_TASK`、`demo_llm()` 以及所有需要的 import。

## 实现思路

```python
def build_agent(llm, *, overrides=None, env=None, confirm=None, trace=None):
    config = load_config(overrides=overrides, env=env)
    registry = ToolRegistry(approval=config["approval"], confirm=confirm)
    register_builtin_tools(registry, config["workspace"])
    recorder = trace if trace is not None else TraceRecorder()

    def run(task, memory_block="", budget=None):
        return run_agent(
            task, llm, registry,
            max_steps=config["max_steps"],
            max_history_chars=config["max_history_chars"],
            memory_block=memory_block, trace=recorder, budget=budget,
        )

    return {"config": config, "registry": registry, "trace": recorder, "run": run}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="minilank", description="mini-lank 离线演示")
    parser.add_argument("task", nargs="?", default=DEMO_TASK)
    parser.add_argument("--demo", action="store_true", help="使用离线脚本模型")
    parser.add_argument("--workspace", default="demo_workspace")
    parser.add_argument("--approval", default="auto", choices=["auto", "confirm", "deny"])
    args = parser.parse_args(argv)
    agent = build_agent(demo_llm(),
                        overrides={"workspace": args.workspace, "approval": args.approval})
    result = agent["run"](args.task)
    print("状态:", result["status"], "| 回答:", result["answer"])
    print("步数:", result["steps"], "| 工具调用:", result["tool_calls"])
    print("轨迹:", agent["trace"].summary())
    return 0 if result["status"] == "done" else 1
```

## 端到端会发生什么

以 `python run.py --demo --workspace demo_workspace` 为例：

1. `demo_llm()` 脚本第 1 条：调用 `calculator("2 + 3 * 4")` → 注册表校验参数 → 执行 → 观察 `"14"`；
2. 第 2 条：调用 `write_file("notes/result.txt", "14")` → 注册表发现 `needs_approval=True` → 默认 `approval="auto"` 放行 → 沙箱校验后写入 `demo_workspace/notes/result.txt` → 观察 `"written: notes/result.txt (2 chars)"`；
3. 第 3 条：调用 `read_file("notes/result.txt")` → 观察 `"14"`；
4. 第 4 条：`{"final": "..."}` → 循环结束：`status="done"`、`tool_calls=3`、`steps=4`；trace 摘要 `success=True, tool_calls=3`。

如果把 `--approval` 改成 `deny`，第 2 条会收到 `error:denied: write_file`，文件不会落盘——模型仍可根据观察继续对话（demo 脚本下一步会读不到文件，最终回答仍会出现，但文件不存在）。

## 常见坑

- `build_agent` 里用 `config.get("max_steps")` 拼错键名，或者忘了把 `max_history_chars` 透传给 `run_agent`；
- 新建 `TraceRecorder()` 却没有把外部传入的 `trace` 用上，或返回的对象与 `run` 实际使用的不一致；
- `run` 闭包每次调用都重新注册工具/新建注册表（会重复报错，也丢掉幂等状态）；
- `main` 用 `sys.argv[1:]` 而不是 `argv` 参数：隐藏测试调用 `solution.main(["--demo", "--workspace", ws])` 时不会生效；
- `--workspace` 没传进 overrides，写文件总是落在当前目录。

## 怎么接到真实模型

mini-lank 的 `MockLLM` 只有 `complete(messages, tools=None)` 一个方法。接真实 API 时写一个适配器即可：

```python
class DeepSeekLLM:
    def __init__(self, client, model="deepseek-chat"):
        self.client, self.model = client, model
        self.breaker = CircuitBreaker(failure_threshold=3, cooldown_seconds=30)

    def complete(self, messages, tools=None):
        return call_with_retry(
            lambda: self._request(messages, tools),
            max_attempts=3, retry_on=(TimeoutError, ConnectionError), breaker=self.breaker,
        )
```

`_request` 负责把 `messages` 与 `tools` 转成 API 格式，并把模型返回（文本或 tool_calls）转成 `{"final": ...}` / `{"tool": ..., "args": ...}`。循环、注册表、轨迹、预算全部不用改。

## 面试会怎么问（八股要点）

- **画一下你的项目架构。** 入口 → 配置 → 注册表/内置工具 → 循环 ↔ LLM，旁挂轨迹/预算/审批/记忆/RAG；强调「模型边界只有 complete 一个接口，工具只经注册表执行」。
- **为什么这么拆模块？** 每个模块单一职责、可单独测试；核心循环不依赖具体模型和具体工具；装配集中在 build_agent，方便替换与注入。
- **工具很多时怎么让模型选对还省 token？** 工具按阶段/权限裁剪，只给当前阶段需要的；描述写清「何时用/别用」；用注册表统一 schema，保持前缀稳定利于 Prompt Caching。
- **怎么离线测试一个 Agent 项目？** 用脚本化 Mock 模型驱动固定决策序列 + 临时工作区 + 隐藏断言，验证工具调用、观察回填、审批拒绝、预算中止与 trace 摘要；评测层再跑固定任务集看通过率。

## 对照 lank 源码

- `lank/cli.py`、`lank/__main__.py`：命令注册与装配；
- `lank/runner.py`：一次任务如何把配置、工具、交互、预算、trace 组装起来；
- `lank/config.py`：配置读取与覆盖规则。

## 一句话记住

**装配入口只做一件事：读配置、建注册表、挂轨迹、把闭包交出去；所有依赖从外面传，才能离线测试、随时换模型。**
