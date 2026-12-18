"""
agent/loop.py - AgentLoop 主循环（design.md §5.5）

状态机：分类 → PLAN → ACT → REVIEW（可迭代）→ DONE
控制：步骤上限、review 迭代上限、用户中断、auto 模式。
"""

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..config import get_config, get_int, get_working_dir
from ..logs import get_logger
from .budget import RunBudget, reset_active_budget, set_active_budget
from .context import set_current_loop
from .executor import Executor
from .interaction import CallbackInteraction, Interaction
from .planner import Planner
from .reviewer import Reviewer
from .types import (
    AgentPhase,
    AgentResult,
    Plan,
    PlanStatus,
    ReviewVerdict,
    StepStatus,
)

logger = get_logger("agent.loop")


def _snapshot_usage(client) -> Tuple[int, int, int]:
    """读取客户端累计 token 计数快照（测试用 FakeClient 无此属性时取 0）"""
    return (
        int(getattr(client, "total_prompt_tokens", 0) or 0),
        int(getattr(client, "total_completion_tokens", 0) or 0),
        int(getattr(client, "total_tokens", 0) or 0),
    )


def _record_phase_usage(usage: Dict[str, Dict[str, int]], phase: str,
                        before: Tuple[int, int, int], client) -> Tuple[int, int, int]:
    """把一段执行的 token 增量累加到 usage[phase]；返回本次增量 (prompt, completion, total)"""
    after = _snapshot_usage(client)
    dp, dc, dt = after[0] - before[0], after[1] - before[1], after[2] - before[2]
    if dp or dc or dt:
        entry = usage.setdefault(
            phase, {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
        entry["prompt_tokens"] += dp
        entry["completion_tokens"] += dc
        entry["total_tokens"] += dt
    return dp, dc, dt


@dataclass
class AgentCallbacks:
    """UI 层回调（cli / tui 实现）"""
    on_text: Optional[Callable] = None            # (text) 流式文本
    on_tool_call: Optional[Callable] = None       # (name, args, result=None) -> bool
    on_plan_render: Optional[Callable] = None     # (plan) 展示计划
    on_plan_confirm: Optional[Callable] = None    # (plan) -> bool 用户确认
    on_step_progress: Optional[Callable] = None   # (step, phase: "start"/"end")
    on_review: Optional[Callable] = None          # (verdict) 展示审核结果
    on_review_confirm: Optional[Callable] = None  # (verdict) -> bool 用户终审
    on_ask_user: Optional[Callable] = None        # (question, options) -> str


class AgentLoop:
    """Plan → Act → Review 状态机"""

    def __init__(self, client, callbacks: Optional[AgentCallbacks] = None,
                 interaction: Optional[Interaction] = None,
                 record_procedure: bool = True):
        self.client = client
        self.callbacks = callbacks or AgentCallbacks()
        # 可插拔交互层：默认包装 callbacks（保持 TUI/CLI/headless 旧行为不变）；
        # 网页/远程场景可注入 QueuedInteraction 等自定义实现
        self.interaction: Interaction = (
            interaction if interaction is not None else CallbackInteraction(self.callbacks)
        )
        # 评测/实验场景可关闭程序性记忆沉淀，避免污染用户长期记忆
        self.record_procedure_enabled = bool(record_procedure)
        self.plan: Optional[Plan] = None
        self._pending_plan: Optional[Plan] = None
        self._pending_verdict: Optional[ReviewVerdict] = None

    def _next_step_id(self) -> int:
        if not self.plan:
            return 1
        return max((s.id for s in self.plan.steps), default=0) + 1

    def run(self, user_input: str, memory_text: str = "",
            history: Optional[List[Dict[str, Any]]] = None,
            _resume_state: Optional[Dict[str, Any]] = None,
            run_id: Optional[str] = None) -> AgentResult:
        """执行一次完整的 plan → act → review 流程

        Args:
            user_input: 用户输入
            memory_text: 注入的记忆上下文（由调用方构建，可选）
            history: 之前的对话历史（让规划阶段理解多轮上下文，可选）
            _resume_state: 内部使用——由 resume() 传入的持久化状态（跳过规划/确认）
            run_id: 可选预生成的任务 id（网页等需要先拿到 id 再轮询 trace 的场景）

        Returns:
            AgentResult
        """
        from .trace import (
            TraceRecorder,
            new_run_id,
            reset_active_trace,
            set_active_trace,
        )
        set_current_loop(self)
        run_id = run_id or new_run_id()
        started_wall = time.time()
        usage: Dict[str, Dict[str, int]] = {}
        # 任务级预算与超时（0 = 不限制）；超限后不再发起新请求
        budget = RunBudget(
            self.client,
            max_tokens=int(get_config("run_max_tokens", 200000) or 0),
            timeout_seconds=float(get_config("run_timeout_seconds", 1800) or 0),
            started_wall=started_wall,
        )
        budget_token = set_active_budget(budget)
        recorder: Optional[TraceRecorder] = None
        trace_token = None
        if bool(get_config("trace_enabled", True)):
            try:
                recorder = TraceRecorder(run_id)
                trace_token = set_active_trace(recorder)
            except Exception as e:
                logger.debug("trace 初始化失败（跳过轨迹记录）: %s", e)
                recorder = None

        resume_state = _resume_state if isinstance(_resume_state, dict) else None
        rounds_used = 0
        parent_run_id = ""
        working_dir_snapshot = get_working_dir()
        if resume_state is not None:
            parent_run_id = str(resume_state.get("run_id") or "")
            rounds_used = max(0, int(resume_state.get("review_rounds_used", 0) or 0))

        def _persist(state_status: str, **extra: Any) -> None:
            """保存当前任务状态（checkpoint，供断点恢复；失败不影响主流程）"""
            if self.plan is None:
                return
            try:
                from . import checkpoint
                payload: Dict[str, Any] = {
                    "version": 1,
                    "run_id": run_id,
                    "parent_run_id": parent_run_id,
                    "status": state_status,
                    "created_at": started_wall,
                    "updated_at": time.time(),
                    "input": user_input[:1000],
                    "working_dir": working_dir_snapshot,
                    "plan": self.plan.to_dict(),
                    "review_rounds_used": rounds_used,
                }
                payload.update(extra)
                checkpoint.save_state(payload)
            except Exception as e:
                logger.debug("保存任务状态失败（不影响主流程）: %s", e)

        def _emit(event_type: str, data: Optional[Dict[str, Any]] = None,
                  phase: Optional[str] = None) -> None:
            if recorder is not None:
                recorder.emit(event_type, data, phase)

        def _finish(success: bool, response: str, phase: AgentPhase,
                    plan: Optional[Plan] = None,
                    state_status: Optional[str] = None) -> AgentResult:
            """统一收尾：写 run_end 事件、保存最终状态并构造 AgentResult"""
            total_p = sum(u.get("prompt_tokens", 0) for u in usage.values())
            total_c = sum(u.get("completion_tokens", 0) for u in usage.values())
            total_t = sum(u.get("total_tokens", 0) for u in usage.values())
            _emit("run_end", {
                "success": bool(success),
                "phase": phase.value,
                "duration_ms": int((time.time() - started_wall) * 1000),
                "usage": {
                    "prompt_tokens": total_p,
                    "completion_tokens": total_c,
                    "total_tokens": total_t,
                },
                "by_phase": usage,
            }, phase=phase.value)
            if state_status and self.plan is not None:
                _persist(state_status)
            return AgentResult(success, response, phase=phase, plan=plan,
                               usage=usage, run_id=run_id)

        def _abort(reason: str, phase: AgentPhase) -> AgentResult:
            """预算/超时中止：保留已完成步骤的汇总，写 run_aborted + paused 状态后收尾"""
            text = budget.reason_text(reason)
            plan = self.plan
            if plan is not None:
                plan.status = PlanStatus.FINISHED
                _persist("paused", aborted_reason=reason, aborted_phase=phase.value)
                done = sum(1 for s in plan.steps if s.status == StepStatus.DONE)
                text += f"\n\n已完成 {done}/{len(plan.steps)} 步：\n" + self._summarize(plan)
            data = budget.snapshot_data(reason)
            data["detail"] = budget.reason_text(reason)
            data["phase"] = phase.value
            data["steps_done"] = (
                sum(1 for s in plan.steps if s.status == StepStatus.DONE) if plan else 0
            )
            data["steps_total"] = len(plan.steps) if plan else 0
            _emit("run_aborted", data, phase=phase.value)
            return _finish(False, text, phase, plan)

        try:
            if resume_state is not None:
                # ── 恢复分支：跳过规划/计划确认，从持久化计划继续未完成步骤 ──
                try:
                    plan = Plan.from_dict(resume_state.get("plan") or {})
                except Exception as e:
                    return _finish(False, f"恢复失败：计划状态损坏（{e}）")
                if not plan.steps:
                    return _finish(False, "恢复失败：状态中没有可执行步骤")
                self.plan = plan
                plan.status = PlanStatus.RUNNING
                for s in plan.steps:
                    if s.status == StepStatus.IN_PROGRESS:
                        s.status = StepStatus.PENDING  # 上次中断在半途的步骤重试
                if recorder is not None:
                    recorder.emit("run_start", {
                        "input": (resume_state.get("input") or user_input or "")[:1000],
                        "memory_chars": 0,
                        "history_messages": 0,
                        "resumed_from": parent_run_id,
                    }, phase="start")
                _emit("plan_resumed", {
                    "from_run_id": parent_run_id,
                    "goal": plan.goal,
                    "review_criteria": plan.review_criteria,
                    "steps": [
                        {"id": s.id, "title": s.title,
                         "action": (s.action or "")[:500],
                         "acceptance": (s.acceptance or "")[:500]}
                        for s in plan.steps
                    ],
                    "steps_done": sum(1 for s in plan.steps if s.status == StepStatus.DONE),
                    "steps_total": len(plan.steps),
                    "imported_usage": resume_state.get("usage_by_phase") or {},
                }, "plan")
                auto = bool(get_config("auto_mode", False)) or bool(get_config("test_mode", False))
                # 旧状态标记为「已接续」，防止重复恢复
                try:
                    import copy
                    from . import checkpoint
                    old_state = copy.deepcopy(resume_state)
                    old_state["status"] = "resumed"
                    old_state["resumed_by"] = run_id
                    old_state["updated_at"] = time.time()
                    checkpoint.save_state(old_state)
                except Exception as e:
                    logger.debug("更新旧任务状态失败（忽略）: %s", e)
                _persist("running")
            else:
                if recorder is not None:
                    recorder.emit("run_start", {
                        "input": user_input[:1000],
                        "memory_chars": len(memory_text or ""),
                        "history_messages": len(history or []),
                    }, phase="start")
                    # 记录本次调用方注入的记忆文本（检索明细见 memory_retrieve/memory_inject 事件）
                    recorder.emit("memory_inject", {
                        "chars": len(memory_text or ""),
                        "source": "caller",
                        "preview": (memory_text or "")[:300],
                    }, phase="start")

                # ── 1. 分类 + 规划 ──
                if recorder is not None:
                    recorder.set_phase("plan")
                _emit("phase_start", {"name": "plan"}, "plan")
                plan_before = _snapshot_usage(self.client)
                plan_started = time.time()
                planner = Planner(
                    self.client,
                    memory_text=memory_text,
                    on_text=self.callbacks.on_text,
                    on_tool_call=self.callbacks.on_tool_call,
                    confirm_tool=self.interaction.confirm_tool,
                )
                success, answer, plan = planner.plan_or_answer(user_input, history=history)
                dp, dc, dt = _record_phase_usage(usage, "plan", plan_before, self.client)
                _emit("phase_end", {
                    "name": "plan",
                    "duration_ms": int((time.time() - plan_started) * 1000),
                    "prompt_tokens": dp,
                    "completion_tokens": dc,
                    "total_tokens": dt,
                }, "plan")
                aborted = budget.exceeded()
                if aborted:
                    if plan is not None and self.plan is None:
                        self.plan = plan
                    return _abort(aborted, AgentPhase.PLAN)
                if not success:
                    return _finish(False, answer, AgentPhase.DONE)
                if plan is None:
                    # 简单问答：直接回答，不进框架
                    return _finish(True, answer, AgentPhase.CLASSIFY)

                self.plan = plan
                plan.status = PlanStatus.CREATED
                _emit("plan_created", {
                    "goal": plan.goal,
                    "review_criteria": plan.review_criteria,
                    "steps": [
                        {"id": s.id, "title": s.title,
                         "action": (s.action or "")[:500],
                         "acceptance": (s.acceptance or "")[:500]}
                        for s in plan.steps
                    ],
                }, "plan")

                # ── 2. 计划确认 ──
                if self.callbacks.on_plan_render:
                    self.callbacks.on_plan_render(plan)
                confirmed = True
                # 自动模式或测试模式：自动通过；否则交给交互层（计划确认）
                auto = bool(get_config("auto_mode", False)) or bool(get_config("test_mode", False))
                if auto:
                    approval_source = "auto"
                else:
                    approval_source = "interaction"
                    try:
                        confirmed = bool(self.interaction.confirm_plan(plan))
                    except Exception as e:
                        logger.warning("计划确认交互异常，按取消处理: %s", e)
                        confirmed = False
                _emit("approval", {
                    "kind": "plan",
                    "approved": bool(confirmed),
                    "source": approval_source,
                }, "plan")
                if not confirmed:
                    plan.status = PlanStatus.ABANDONED
                    _emit("plan_abandoned", {"auto": False}, "plan")
                    return _finish(False, "任务已取消", AgentPhase.PLAN, plan,
                                   state_status="abandoned")
                plan.status = PlanStatus.RUNNING
                _emit("plan_confirmed", {"auto": auto}, "plan")
                _persist("running")

            # ── 3. 执行 + 4. 审核（可迭代） ──
            executor = Executor(self.client, self.callbacks,
                                confirm_tool=self.interaction.confirm_tool,
                                budget_check=budget.exceeded,
                                on_step_end=lambda: _persist("running"))
            reviewer = Reviewer(self.client)
            max_review = get_int("max_review_rounds", 3)

            # 迭代 = 1 次初始执行 + 最多 max_review 次「审核未达标→补步→重跑」
            prev_done = -1
            for round_idx in range(rounds_used, max_review + 1):
                aborted = budget.exceeded()
                if aborted:
                    return _abort(aborted, AgentPhase.REVIEW)
                if recorder is not None:
                    recorder.set_phase("act")
                _emit("phase_start", {"name": "act", "round": round_idx + 1}, "act")
                act_started = time.time()
                act_before = _snapshot_usage(self.client)
                executor.execute_plan(plan)
                dp, dc, dt = _record_phase_usage(usage, "act", act_before, self.client)
                _emit("phase_end", {
                    "name": "act",
                    "round": round_idx + 1,
                    "duration_ms": int((time.time() - act_started) * 1000),
                    "prompt_tokens": dp,
                    "completion_tokens": dc,
                    "total_tokens": dt,
                }, "act")
                aborted = budget.exceeded()
                if aborted:
                    return _abort(aborted, AgentPhase.REVIEW)
                done_now = sum(1 for s in plan.steps if s.status == StepStatus.DONE)

                # 有 blocked 步骤也进入 review（断点续传）：
                # 让审核基于 blocked 步骤的产出/受阻原因，决定补哪些新步骤
                if recorder is not None:
                    recorder.set_phase("review")
                _emit("phase_start", {"name": "review", "round": round_idx + 1}, "review")
                review_started = time.time()
                review_before = _snapshot_usage(self.client)
                verdict = reviewer.review(plan)
                dp, dc, dt = _record_phase_usage(usage, "review", review_before, self.client)
                _emit("phase_end", {
                    "name": "review",
                    "round": round_idx + 1,
                    "duration_ms": int((time.time() - review_started) * 1000),
                    "prompt_tokens": dp,
                    "completion_tokens": dc,
                    "total_tokens": dt,
                }, "review")
                aborted = budget.exceeded()
                if aborted:
                    return _abort(aborted, AgentPhase.REVIEW)
                if verdict is None:
                    _emit("review", {
                        "round": round_idx + 1,
                        "deliverable": None,
                        "error": "review_not_submitted",
                    }, "review")
                    # 审核失败（模型未提交判定）：告知用户后按当前结果交付
                    plan.status = PlanStatus.FINISHED
                    text = self._summarize(plan) + "\n\n（⚠️ 审核未完成，已按当前结果交付）"
                    if self.callbacks.on_review:
                        try:
                            self.callbacks.on_review(
                                ReviewVerdict(deliverable=True,
                                              summary="审核未完成，已按当前结果交付"))
                        except Exception:
                            pass
                    return _finish(True, text, AgentPhase.REVIEW, plan,
                                   state_status="done")

                _emit("review", {
                    "round": round_idx + 1,
                    "deliverable": bool(verdict.deliverable),
                    "summary": (verdict.summary or "")[:500],
                    "issues": list(verdict.issues or [])[:10],
                    "issues_count": len(verdict.issues or []),
                    "new_steps_count": len(verdict.new_steps or []),
                }, "review")
                rounds_used = max(rounds_used, round_idx + 1)

                if self.callbacks.on_review:
                    self.callbacks.on_review(verdict)

                if verdict.deliverable:
                    plan.status = PlanStatus.FINISHED
                    text = verdict.summary or self._summarize(plan)
                    # 用户终审（auto 模式直接通过；否则交给交互层）
                    if auto:
                        accepted = True
                        accept_source = "auto"
                    else:
                        accept_source = "interaction"
                        try:
                            accepted = bool(self.interaction.confirm_review(verdict))
                        except Exception as e:
                            logger.warning("终审交互异常，按未确认处理: %s", e)
                            accepted = False
                    _emit("approval", {
                        "kind": "review",
                        "approved": bool(accepted),
                        "source": accept_source,
                    }, "review")
                    if accepted:
                        self._record_procedure(plan)
                        return _finish(True, text, AgentPhase.REVIEW, plan,
                                       state_status="done")
                    # 用户终审驳回：如实标记未确认，可继续对话修改（不进入可恢复状态）
                    return _finish(
                        False, text + "\n\n（你未确认交付，可继续提出修改要求）",
                        AgentPhase.REVIEW, plan, state_status="rejected",
                    )

                # 未达标：追加新步骤，继续执行
                # ── 稳健性护栏：无进展早停 ──
                # 本轮完成步骤数相比上一轮毫无增长（且未交付），继续整盘重跑
                # 只会成倍消耗 token 而难以突破，提前止损。
                if prev_done >= 0 and done_now <= prev_done:
                    logger.info("本轮无进展（完成 %d 步），提前结束迭代以节省开销", done_now)
                    break
                prev_done = done_now

                if not verdict.new_steps:
                    break  # 无新步骤可做
                existing_ids = {s.id for s in plan.steps}
                added = 0
                for s in verdict.new_steps:
                    if s.id not in existing_ids:
                        plan.steps.append(s)
                        existing_ids.add(s.id)
                        added += 1
                logger.info("审核未达标，追加 %d 个新步骤", added)
                if round_idx >= max_review:
                    break  # 已达补充上限，末轮追加的步骤不再重跑
                _persist("running")

            # ── 超限或受阻 ──
            plan.status = PlanStatus.FINISHED
            all_done = all(s.status == StepStatus.DONE for s in plan.steps)
            return _finish(
                all_done, self._summarize(plan), AgentPhase.REVIEW, plan,
                state_status="done" if all_done else "failed",
            )

        finally:
            reset_active_budget(budget_token)
            if trace_token is not None:
                reset_active_trace(trace_token)
            set_current_loop(None)

    def resume(self, run_id: str) -> AgentResult:
        """从持久化状态恢复未完成任务（生成新 run_id 接续，旧 run 标记为 resumed）

        跳过规划与计划确认，直接从未完成（PENDING）步骤继续执行，随后走 REVIEW。
        """
        from . import checkpoint

        state = checkpoint.load_state(run_id)
        if state is None:
            return AgentResult(False, f"未找到可恢复的任务状态: {run_id}")
        if not checkpoint.is_resumable_state(state):
            status = str(state.get("status") or "unknown")
            if state.get("resumed_by"):
                return AgentResult(
                    False,
                    f"任务 {run_id} 已由 {state.get('resumed_by')} 接续，无需重复恢复",
                )
            return AgentResult(False, f"任务 {run_id} 当前状态为 {status}，无法恢复")
        plan_data = state.get("plan") or {}
        if not isinstance(plan_data, dict) or not plan_data.get("steps"):
            return AgentResult(False, f"任务 {run_id} 的状态缺少计划步骤，无法恢复")
        user_input = str(state.get("input") or plan_data.get("goal") or "")
        return self.run(user_input, memory_text="", history=None, _resume_state=state)

    def _record_procedure(self, plan: Plan) -> None:
        """把成功交付的计划沉淀为程序性记忆（纯本地、不调 API），供后续相似任务复用套路"""
        if not getattr(self, "record_procedure_enabled", True):
            return
        if not get_config("memory_procedural_enabled", True):
            return
        try:
            done = [s for s in plan.steps if s.status == StepStatus.DONE]
            if not done:
                return
            steps = [
                {"title": s.title, "action": s.action, "acceptance": s.acceptance}
                for s in done
            ]
            from ..memory import add_procedure
            add_procedure(plan.goal, steps, review_criteria=plan.review_criteria)
            logger.info("已沉淀程序性记忆：%s（%d 步）", plan.goal[:40], len(steps))
        except Exception as e:
            logger.info("程序性记忆沉淀跳过（不影响主流程）: %s", e)

    def _summarize(self, plan: Plan) -> str:
        lines = [f"📋 任务「{plan.goal}」执行结束", ""]
        done = [s for s in plan.steps if s.status == StepStatus.DONE]
        blocked = [s for s in plan.steps if s.status == StepStatus.BLOCKED]
        pending = [s for s in plan.steps if s.status == StepStatus.PENDING]
        lines.append(f"完成 {len(done)}/{len(plan.steps)} 步：")
        for s in done:
            lines.append(f"  ✅ {s.title}")
            if s.summary:
                lines.append(f"     结果: {s.summary[:100]}")
        for s in blocked:
            lines.append(f"  ⛔ {s.title}（{s.summary[:60]}）")
        for s in pending:
            lines.append(f"  ⏳ {s.title}（未执行）")
        return "\n".join(lines)
