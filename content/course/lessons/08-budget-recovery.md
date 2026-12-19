## 为什么学这一关

能跑起来的 Agent 只是玩具。长任务可能烧光预算、卡死、中途失败——**让它花得起、停得下、还能接着跑**，才是能交付的工程。

## 核心知识

### 1. 任务级预算与超时

- **Token 预算**：`run_max_tokens`（0 表示不限），按客户端累计 token 的增量计算；
- **墙钟超时**：`run_timeout_seconds`；
- **拦截点要尽量早**：每次 API 请求发起前、每步开始前、阶段边界都检查一次，而不是等结束才看账单。

超限后不是「崩溃」，而是**干净中止**：保留已完成步骤的汇总，标记未完成步骤，写入 `run_aborted` 事件，返回 `success=False` 和原因说明。

### 2. 断点恢复（Checkpoint + Resume）

- 运行过程中把状态落盘：计划快照（每步状态/摘要）、`status`、`review_rounds_used`、工作目录等；
- 中止时状态记为 `paused`，正常收尾则记 `done/failed`；
- 恢复时**新开一个 run** 来接续旧 run：跳过规划和计划确认、把 `in_progress` 重置为 `pending`、只执行未完成步骤、沿用审核轮次计数；
- 旧 run 标记为 `resumed` 并指向新 run，避免重复恢复。

### 3. 幂等：重试与恢复的底线

超时、重试、重复规划都可能让同一个写操作被触发多次。做法：

- 工具声明只读/幂等元数据，**只给只读或幂等工具自动重试**；
- 幂等写工具可缓存成功结果（键 = 工具名 + 工作目录 + 参数哈希），命中直接返回；
- 文件用原子写（临时文件 + 替换）；数据库用幂等键/唯一约束；**读操作不要缓存**（会读到旧数据）。

### 4. 错误分类与退避重试

- **可重试**：429 限流、5xx、连接失败、超时 → 指数退避 + 最大次数；
- **不重试**：400 参数/结构错误、401 认证失败（也不应降级备用模型）、403、404；
- 流式请求带 `stream_options.include_usage` 才能拿到 usage；遇到不认识该参数的供应商，400 时去参重试一次。

## 本关代码实战

实现 `prepare_resume(state)`：状态为 `running` 或 `paused` 且有步骤时才可恢复；只保留未完成步骤（`status != "done"`），把 `in_progress` 重置为 `pending`，返回 `{"steps": [...], "review_rounds_used": int}`；不可恢复时抛 `ValueError`。写一遍你就懂了「续跑只跑剩下的」。

## lank 源码对照

- `lank/agent/budget.py`：`RunBudget`、`BudgetExceeded`、ContextVar 活动预算。
- `lank/agent/checkpoint.py`：状态落盘 `~/.lank/runs/<run_id>.state.json`、`is_resumable_state()`。
- `lank/agent/loop.py`：`_abort()` 写 `run_aborted`；`AgentLoop.resume()` 新 run 接续。
- `lank/resume_cli.py`：`lank resume <run_id>`。
- `lank/tools/__init__.py`：幂等结果缓存与 `tool_idempotent_hit` 事件。

## 一句话记住

长任务三件套：**预算护栏 + checkpoint + 幂等**；中止不是清空，而是存档。
