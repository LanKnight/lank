"""
runs_cli.py - `lank runs` 命令实现（纯标准库，不依赖 rich/prompt_toolkit）

  lank runs [list] [--limit N] [--json]
  lank runs show <run_id> [--json]

拆成独立模块便于：离线测试、脚本调用、后续网页后端复用同一份汇总/格式化逻辑。
"""

import json
from typing import List


def run_runs_command(args: List[str]) -> int:
    """处理 `lank runs` 子命令，返回进程退出码"""
    from .agent import trace as trace_mod

    args = list(args or [])
    sub = args[0] if args else "list"
    rest = list(args[1:]) if args else []
    as_json = "--json" in rest
    rest = [a for a in rest if a != "--json"]

    if sub in ("list", "ls"):
        limit = 20
        if "--limit" in rest:
            idx = rest.index("--limit")
            if idx + 1 >= len(rest):
                print("--limit 需要一个数字参数")
                return 2
            try:
                limit = int(rest[idx + 1])
            except ValueError:
                print("--limit 需要一个数字参数")
                return 2
        runs = trace_mod.list_runs(limit=limit)
        if as_json:
            print(json.dumps(runs, ensure_ascii=False, indent=2, default=str))
            return 0
        if not runs:
            print("还没有任务轨迹。运行一次 `lank run` 或 `lank ai` 后再来查看。")
            return 0
        print(f"最近 {len(runs)} 次任务轨迹（目录: {trace_mod.RUNS_DIR}）:")
        resumable_ids = []
        for r in runs:
            ok = r.get("success")
            if ok is True:
                status = "成功"
            elif r.get("aborted_reason"):
                status = f"中止({r.get('aborted_reason')})"
            elif ok is False:
                status = "失败"
            else:
                status = "未知"
            dur = r.get("duration_s") or 0.0
            goal = str(r.get("goal") or r.get("input") or "(无标题)").replace("\n", " ")
            if len(goal) > 36:
                goal = goal[:35] + "…"
            suffix = ""
            if r.get("resumable"):
                suffix = "  [可恢复]"
                resumable_ids.append(str(r.get("run_id") or ""))
            elif r.get("resumed_by"):
                suffix = f"  [已接续->{r.get('resumed_by')}]"
            print(
                f"  [{status}] {r.get('run_id')}  "
                f"{dur:5.1f}s  tokens={int(r.get('total_tokens') or 0):<6}  "
                f"steps={r.get('steps_done', 0)}/{r.get('steps_total', 0)}  {goal}{suffix}"
            )
        if resumable_ids:
            print(f"可恢复任务: lank resume {resumable_ids[0]}")
        return 0

    if sub == "show":
        if not rest:
            print("用法: lank runs show <run_id> [--json]")
            return 2
        run_id = rest[0]
        try:
            events = trace_mod.load_run(run_id)
        except (FileNotFoundError, ValueError) as e:
            print(f"错误: {e}")
            return 1
        if as_json:
            print(json.dumps(events, ensure_ascii=False, indent=2, default=str))
            return 0
        summary = trace_mod.summarize_events(events)
        title = str(summary.get("goal") or summary.get("input") or "")[:80].replace("\n", " ")
        ok = summary.get("success")
        status = "成功" if ok is True else ("未成功" if ok is False else "未知")
        print(f"run: {summary.get('run_id') or run_id}  任务: {title}")
        print(
            f"结果: {status}  阶段: {summary.get('phase') or '-'}  "
            f"耗时: {summary.get('duration_s', 0)}s  tokens: {summary.get('total_tokens', 0)}  "
            f"工具调用: {summary.get('tool_calls', 0)}"
        )
        if summary.get("aborted_reason"):
            print(f"中止原因: {summary.get('aborted_reason')}")
        if summary.get("run_status"):
            _resume_hint = (f"（可恢复: lank resume {summary.get('run_id') or run_id}）"
                            if summary.get("resumable") else "")
            print(f"状态: {summary.get('run_status')}{_resume_hint}")
        if summary.get("resumed_from"):
            print(f"由上次任务恢复: {summary.get('resumed_from')}")
        print("-" * 72)
        for event in events:
            print(trace_mod.format_event(event))
        return 0

    print("用法: lank runs [list] [--limit N] [--json] | lank runs show <run_id> [--json]")
    return 2
