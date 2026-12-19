## 为什么学这一关

一个 Agent 不可能把所有工具都自己写死。真实项目里需要接外部系统（MCP）、把大任务拆给子智能体（Subagent）、把团队经验沉淀成可复用流程（Skill）。**分清它们各自的边界，才不会把简单问题复杂化。**

## 核心知识

### 1. MCP：让工具接入标准化

MCP（Model Context Protocol）用统一协议把外部工具与数据接给模型：

- **Host**：宿主应用（如你的 Agent），内部为每个 Server 维护一个 **Client**；
- **Server**：向 Client 暴露三类能力——**Tools**（可调用工具）、**Resources**（可读资源）、**Prompts**（提示模板）；
- 常见传输：stdio（本地子进程，按行 JSON-RPC 2.0）与 Streamable HTTP；
- 典型交互：`initialize` → `notifications/initialized` → `tools/list`（分页）→ `tools/call`。

lank 的最小实现只做 stdio + Tools：发现的工具注册为 `mcp__<server>__<tool>`，仅在 ACT 阶段可见、默认需确认、输出按不可信外部内容处理；单个 Server 失败只记录，不影响主流程。

### 2. Subagent：上下文隔离的委派

复杂任务里，把一部分工作交给子智能体：

- **好处**：子任务在独立上下文里跑，不污染父对话；只把摘要回传；适合调研、批量处理。
- **要限制**：递归深度、结果长度、共享父级审批与预算；子智能体工具集排除「再委派 / 提问用户 / 计划控制」以防失控。
- lank 的 `subagent` 工具：独立上下文只传 task，只回传「摘要 + 工具数/tokens/耗时」，带深度护栏。

### 3. Skill：渐进式披露的可复用流程

Skill 是用 Markdown 写的「怎么做」——`SKILL.md` 包含元数据（name/description/tags）和流程正文，可附带 `references/` 文件。

**渐进式披露**：

1. 系统提示词里只放**技能索引**（名称 + 一句话描述），控制字符预算；
2. 模型判断相关时调用 `load_skill(name)` 读取正文；
3. 需要细节时再读取附带引用文件，且有字符上限。

### 4. 这几个东西到底怎么区分

| 概念 | 回答什么问题 | 形态 |
|------|--------------|------|
| Function Calling | 模型怎么发起工具调用 | 模型输出的结构化机制 |
| MCP | 工具和数据从哪里来、怎么连 | 标准协议 |
| Skill | 这类事应该按什么流程做 | 可复用的流程指引 |
| Subagent | 这件事交给谁做、在哪做 | 隔离上下文的执行者 |
| 程序性记忆 | 成功的套路怎么自动留下来 | 任务成功后自动沉淀的步骤摘要 |

### 5. 多智能体的收益与代价

收益：分工、并行、职责边界清晰；代价：通信成本、上下文同步、调试困难、成本放大、错误传播。**单 Agent 能做好就不急着多 Agent**。

## lank 源码对照

- `lank/mcp_client.py` + `lank/mcp_cli.py`：stdio 握手、工具发现、调用、清理与配置加载。
- `lank/tools/subagent_tools.py`：上下文隔离、深度护栏、摘要回传、trace 事件。
- `lank/skills.py` + `lank/tools/skill_tools.py` + `lank/skill_cli.py`：SKILL.md 解析、索引注入、`load_skill`、references 二级加载与路径安全。

## 一句话记住

**FC 是机制、MCP 是连接、Skill 是流程、Subagent 是隔离执行、程序性记忆是自动沉淀**——先问清问题属于哪一层，再选工具。
