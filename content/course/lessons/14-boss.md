## 终极挑战说明

前面 13 关的零件都在这里汇合：**循环、终止条件、工具审批、预算、可观测**。你将实现一个最小的「受控 Agent 运行时」，然后把整个 lank 项目讲成一段能承受追问的经历。

## 本关目标

1. 写出 `run_guarded_agent(think, tools, approve, max_steps, max_tool_calls)`：在保留 ReAct 循环的基础上，加入**审批门、未知工具防护、工具异常分类、步数/工具调用双上限**，并记录完整轨迹；
2. 能用一条清晰的链路介绍 lank：**问题 → 机制 → 取舍 → 证据（代码/测试/数据）**；
3. 面对综合追问（安全、恢复、评测、框架选型）能快速定位到对应知识块。

## 综合代码实战

函数签名与行为：

- `think(observations)` 返回 `{"final": "..."}` 或 `{"tool": "name", "args": {...}}`；
- `tools` 是 `name → callable(args) -> str`；
- `approve(name, args)` 返回 `True/False`；
- 每轮把观察追加到 `observations`（列表传给 `think`）；
- 非最终行动都算一次「工具行动」：超过 `max_tool_calls` 立即以 `status="budget"` 结束（不再执行该行动）；
- 行动处理：
  - 工具不存在 → 观察 `"unknown_tool:<name>"`；
  - `approve` 返回 False → 观察 `"denied:<name>"`，**不执行**工具；
  - 工具抛异常 → 观察 `"error:<异常类名>"`；
  - 成功 → 观察 `str(result)`；
- 达到 `max_steps` 次思考仍无最终回答 → `status="max_steps"`；
- 返回 `{"status": "done"|"max_steps"|"budget", "answer": str, "observations": list, "tool_calls": int}`。

## 面试串讲：把 14 关串成 3 分钟

1. **它是什么**：一个从零手写 ReAct 框架的私有终端 Agent；不是聊天壳，而是把 Agent 机制做透。
2. **核心机制**：分类 → 规划（带验收标准）→ 逐步执行 → 验收审核 → 补步迭代；按阶段裁剪工具集、终结型工具提前收尾。
3. **可靠性**：任务预算与超时、断点恢复、幂等缓存、确认门 fail-closed、工作区沙箱、外部内容不可信标记、熔断限流配额。
4. **证据**：trace 事件流可回放、`lank eval` 固定任务集回归、131 个离线测试、RAG 检索评测。
5. **取舍与边界**：手写换取可控性；如实说明未做的（Streamable HTTP、Rerank、OS 级沙箱、LLM-as-Judge）。

## 求职材料

- 简历要点、60 秒介绍、12 个高频追问与答题要点、模拟面试流程：见站内「求职指南」。
- 综合八股抽题：本关从前面各章抽了 5 道高频题，全部答得出就说明你具备了串讲能力。

## 一句话记住

**能把这套系统用「机制 + 取舍 + 证据」讲清楚，比多背十个名词更能拿到 Agent 开发岗。**
