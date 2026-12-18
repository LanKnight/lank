"""
resume_cli.py - `lank resume <run_id>` 恢复中断/超限任务（非交互执行）

用法：lank resume <run_id> [--cwd DIR]

行为：
  - 读取 ~/.lank/runs/<run_id>.state.json，校验状态可恢复（running / paused）
  - 默认回到原任务工作目录（state.working_dir），可用 --cwd 覆盖
  - 以 AutoInteraction 接续执行剩余 PENDING 步骤并进入 REVIEW（新 run_id，旧 run 标记 resumed）
"""

import os
import sys
from contextlib import contextmanager
from typing import Callable, List, Optional

RESUME_USAGE = "用法: lank resume <run_id> [--cwd DIR]"


@contextmanager
def _pushd(path: str):
    prev = os.getcwd()
    os.chdir(str(path))
    try:
        yield
    finally:
        os.chdir(prev)


def resume_task(run_id: str, cwd: Optional[str] = None,
                client_factory: Optional[Callable[[], object]] = None,
                record_procedure: bool = True) -> int:
    """恢复一个中断/超限的任务，返回退出码（0 成功，1 失败/不可恢复）"""
    from .agent import AgentCallbacks, AgentLoop
    from .agent import checkpoint
    from .agent.interaction import AutoInteraction
    from .config import working_dir_override

    state = checkpoint.load_state(run_id)
    if state is None:
        print(f"错误: 未找到可恢复的任务状态: {run_id}")
        return 1
    if not checkpoint.is_resumable_state(state):
        status = str(state.get("status") or "unknown")
        extra = (f"（已由 {state.get('resumed_by')} 接续）"
                 if state.get("resumed_by") else "")
        print(f"错误: 任务 {run_id} 状态为 {status}，无法恢复{extra}")
        return 1

    plan_data = state.get("plan") or {}
    workdir = cwd or str(state.get("working_dir") or "") or os.getcwd()
    if not os.path.isdir(workdir):
        print(f"错误: 工作目录不存在: {workdir}（可用 --cwd 指定）")
        return 1

    if client_factory is None:
        try:
            from .ai_client import AIClient
            client = AIClient()
            ready, msg = client.is_ready()
            if not ready:
                print(f"错误: {msg}")
                return 1
        except ImportError as e:
            print(f"错误: 缺少依赖: {e}")
            return 1
    else:
        client = client_factory()

    steps = plan_data.get("steps") or []
    done = sum(1 for s in steps if isinstance(s, dict) and s.get("status") == "done")
    goal = str(plan_data.get("goal") or state.get("input") or "")
    print(f"恢复任务: {run_id}  目标: {goal[:80]}")
    print(f"工作目录: {workdir}  已完成: {done}/{len(steps)} 步")

    def on_text(text):
        if text:
            sys.stdout.write(str(text))
            sys.stdout.flush()

    def on_tool_call(name, args, result=None):
        if result is None:
            print(f"\n[工具] {name}")
        else:
            preview = str(result).replace("\n", " ")[:160]
            print(f"[工具] {name} -> {preview}")
        return True

    def on_step_progress(step, phase):
        if phase == "start":
            print(f"\n[步骤 {step.id}] {step.title}")
        else:
            print(f"[步骤 {step.id}] 结束: {step.status.value} "
                  f"{str(step.summary or '')[:120]}")

    def on_review(verdict):
        if verdict.deliverable:
            print("[审核] 可交付")
        else:
            print("[审核] 未达标，追加步骤")

    callbacks = AgentCallbacks(
        on_text=on_text,
        on_tool_call=on_tool_call,
        on_step_progress=on_step_progress,
        on_review=on_review,
    )

    with working_dir_override(workdir), _pushd(workdir):
        loop = AgentLoop(client, callbacks=callbacks,
                         interaction=AutoInteraction(),
                         record_procedure=record_procedure)
        result = loop.resume(run_id)

    print("\n" + "=" * 40)
    print(result.response or "（无输出）")
    if getattr(result, "run_id", ""):
        print(f"任务轨迹: {result.run_id}（回放: lank runs show {result.run_id}）")
    return 0 if result.success else 1


def run_resume_command(args: List[str]) -> int:
    """处理 `lank resume` 子命令，返回退出码"""
    args = list(args or [])
    if not args or args[0] in ("-h", "--help"):
        print(RESUME_USAGE)
        return 0 if args else 2
    run_id = None
    cwd = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--cwd":
            if i + 1 >= len(args):
                print("--cwd 需要一个目录参数")
                return 2
            cwd = args[i + 1]
            i += 2
        elif a.startswith("-"):
            print(f"未知参数: {a}\n{RESUME_USAGE}")
            return 2
        else:
            if run_id is not None:
                print(RESUME_USAGE)
                return 2
            run_id = a
            i += 1
    if not run_id:
        print(RESUME_USAGE)
        return 2
    return resume_task(run_id, cwd=cwd)
