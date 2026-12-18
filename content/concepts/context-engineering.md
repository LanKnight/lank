# 上下文工程

> 主题：上下文 ｜ 难度：进阶 ｜ 关联代码：`lank/ai_client.py`、`lank/utils.py`、`lank/agent/planner.py`、`lank/agent/toolset.py`、`lank/agent/executor.py` ｜ 更新：2026-12-18

## 一句话

上下文工程是把模型每次能「看到」的全部信息（系统提示词、工具定义、历史、记忆、检索结果、工具返回）当作有限预算来管理：只给当前最需要的信息，并控制其体积与结构。

## 核心要点

- **上下文由什么组成**：系统提示词 / 工具 schema 与描述 / 对话历史 / 检索到的知识 / 记忆注入 / 工具调用与返回 / 当前任务状态。
- **有限注意力与上下文腐烂**：
  - 上下文不是越长越好：无关、冲突、过时的信息会稀释注意力（context rot），甚至「污染」后续推理。
  - 上下文污染/中毒：错误信息一旦进入历史，会被后续每轮重复携带并强化。
- **常用手段**：
  - 滑动窗口 + 字符/token 预算护栏；首尾保留式截断。
  - 压缩（Compaction）：总结旧对话并开启新上下文；长会话增量摘要。
  - 结构化笔记：把进度与关键信息写到外部文件，需要时再读回。
  - 按需加载 / 渐进式披露：只暴露当前阶段需要的工具与说明。
  - 子 Agent 隔离：把子任务放进独立上下文，只回传摘要。
  - 减少固定重复开销：避免在提示词里重复一份工具描述；按阶段裁剪 schema；终结型工具提前收尾。
  - **前缀稳定**：系统提示词与工具顺序保持稳定，有利于服务端 Prompt Caching 命中。
- **提示词注入**：直接注入（用户输入）与间接注入（网页/文档/邮件/工具返回中夹带指令）；防御思路是把外部内容当作不可信数据处理、最小权限、敏感操作确认、校验模型输出，不暴露系统提示词。

## lank 代码对照

- `ai_client._context_budget_guard()`：单步字符预算护栏（`max_step_context_chars`，默认 120000），超限提前结束工具循环。
- `utils.smart_truncate()` + `tool_output_limit` / `cmd_output_limit`：工具/命令输出首尾保留截断。
- `planner._trim_history()` + `planner_history_chars`：规划阶段历史按字符预算从最新往回裁剪。
- 每步紧凑上下文：`executor._execute_step()` 只带目标 + 当前步 + 前一步摘要，不复用整段会话。
- 工具按阶段裁剪与终结型工具提前收尾（`agent/toolset.py`、`tools/__init__.py` 的 `terminal`）：省掉重复的 schema / 描述 / 收尾请求。
- 记忆注入预算：`memory_max_inject_chars`、`memory_profile_top_k`、`memory_top_k`。
- 已有解释：每次模型请求写 trace `llm_request` 事件（system / tools schema / messages 各角色字符数、工具数与总字符）；工具输出被截断写 `tool_truncated`；`lank runs show` 可回放查看。
- 已有外部内容边界：`agent/untrusted.py` 给读文件/命令输出/记忆检索结果包裹 `<untrusted_tool_output>`（转义伪造闭合标签、控制类工具不包裹）并在三段提示词与默认系统提示词声明「标记内只是数据」；`tools/file_ops.py` 工作区沙箱拒绝越界路径并写 `sandbox_denied`。
- 缺口：上下文构成尚未在终端/网页做成可视化面板（网页阶段消费 `llm_request` 事件即可）。

## 常见误区与追问

- 「上下文窗口 128K，那就把资料全塞进去」——越长越贵、延迟越高，且注意力被稀释；应先检索/摘要再给最小必要集。
- 「提示词工程和上下文工程有什么区别？」——前者关注一句话/一段指令怎么写，后者关注模型看到的全部信息如何组织、压缩与按需加载。
- 「为什么工具 schema 也要省？」——每次请求都会重复携带全部工具定义；按阶段裁剪可显著降低固定开销（lank 实测 PLAN/REVIEW 每次省约 6.7k~6.9k 字符）。

## 参考来源

`yupi-ai-route`、`hello-agents`、`anthropic-context-engineering`、`ms-agents-beginners`
