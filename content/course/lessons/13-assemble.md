# 装配入口：把零件装成能跑的项目

> 第 13 步：实现 `minilank/cli.py`——把配置、工具、轨迹与循环装成一台能运行的 Agent。

## 这一步做什么

- `build_agent(...)`：按配置装配，返回 `{"config", "registry", "trace", "run"}`；
- `main(argv=None)`：命令行入口，`python run.py --demo` 跑通整条链路。

## 在框架里的位置

```text
run.py → cli.main(argv)
          ├─ demo_llm()（骨架提供：calculator → write_file → read_file → final）
          ├─ build_agent(llm, overrides={workspace, approval})
          │    ├─ load_config(...)                    [config.py]
          │    ├─ ToolRegistry(approval, confirm)     [tools/__init__.py]
          │    │    └─ register_builtin_tools(...)    [tools/builtin.py]
          │    ├─ TraceRecorder()                     [agent/trace.py]
          │    └─ run 闭包 → run_agent(...)           [agent/loop.py]
          └─ result = agent["run"](task) → 打印 → 返回退出码
```

依赖注入的好处：`llm`、`confirm`、`trace` 都从参数传入，测试时可以换成 `MockLLM` 和假时钟，完全离线跑。

## 规则速查

`build_agent(llm, *, overrides=None, env=None, confirm=None, trace=None)`

| 字段 | 内容 |
|---|---|
| `config` | `load_config(overrides=overrides, env=env)` |
| `registry` | `ToolRegistry(approval=config["approval"], confirm=confirm)` + `register_builtin_tools(registry, config["workspace"])` |
| `trace` | 传入的 `trace`，没有则新建 `TraceRecorder()` |
| `run` | `run(task, memory_block="", budget=None)` → 调用 `run_agent(...)`，传入 `max_steps=config["max_steps"]`、`max_history_chars=config["max_history_chars"]`、`memory_block`、`trace`、`budget` |

`main(argv=None)`

| 参数 | 默认 / 说明 |
|---|---|
| 位置参数 `task` | 缺省 `DEMO_TASK` |
| `--demo` | 使用 `demo_llm()` 离线脚本模型 |
| `--workspace` | 默认 `demo_workspace` |
| `--approval` | 默认 `auto`，只接受 `auto / confirm / deny` |
| 行为 | 装配 `demo_llm()`，overrides 传 workspace 与 approval，运行一次并打印结果 |
| 返回 | `status == "done"` 返回 `0`，否则 `1` |

## 一步步写

1. **build_agent**：
   ```python
   config = load_config(overrides=overrides, env=env)
   registry = ToolRegistry(approval=config["approval"], confirm=confirm)
   register_builtin_tools(registry, config["workspace"])
   recorder = trace if trace is not None else TraceRecorder()

   def run(task, memory_block="", budget=None):
       return run_agent(
           task, llm, registry,
           max_steps=config["max_steps"],
           max_history_chars=config["max_history_chars"],
           memory_block=memory_block,
           trace=recorder,
           budget=budget,
       )
   return {"config": config, "registry": registry, "trace": recorder, "run": run}
   ```
2. **main**：用 `argparse` 定义参数 → `build_agent(...)` → `result = agent["run"](args.task)` → `print(...)` → `return 0 if result["status"] == "done" else 1`
   打印内容要包含 `status`、`answer`、步数、工具调用、`trace.summary()`（测试检查输出里有 `"done"` 和 `"14"`）。

## 端到端会发生什么

`demo_llm()` 是 4 步脚本：

```text
calculator("2 + 3 * 4") → 14
write_file("notes/result.txt", "14") → written: notes/result.txt (2 chars)
read_file("notes/result.txt") → 14
final → "2 + 3 * 4 = 14，已写入 notes/result.txt 并读回确认。"
```

所以 `steps == 4`、`tool_calls == 3`；文件落在 `workspace/notes/result.txt`，内容为 `14`。

## 易错点

- `approval="deny"` 时 `write_file` 被拒（观察是 `error:denied: write_file`），但任务仍以 `done` 结束——模型收到拒绝后给出 final。
- `approval="confirm"` 且传了 `confirm` 回调时，回调必须返回 `True` 才真正写文件。
- `run` 忘了把 `memory_block` 传给 `run_agent`：系统提示词里看不到记忆。
- 忘了把 `--workspace` / `--approval` 放进 overrides。

## 一句话记住

**在入口一处把配置、工具、轨迹、循环装配好，其余模块只依赖注入进来的接口。**
