"""
eval_cli.py - `lank eval` 命令实现（纯标准库，便于离线测试与复用）

用法：
  lank eval                     运行默认评测集 smoke
  lank eval <suite|路径>        运行指定评测集
  lank eval --list              列出可用评测集
选项：
  --task ID         只跑指定任务（可重复）
  --model NAME      覆盖评测使用模型
  --keep            保留每个任务的工作区产物
  --workdir DIR     指定工作区根目录（默认临时目录，结束后清理）
  --json            输出机器可读报告（含与上次对比）
  --no-save         不把本次报告写入 ~/.lank/evals/<suite>.jsonl

退出码：0 全部任务通过；1 有任务未通过 / 运行失败；2 参数或配置错误
"""

import json
from typing import Any, Callable, Dict, List, Optional

from .eval_runner import (
    compare_reports,
    evals_roots,
    load_previous_report,
    load_suite,
    resolve_suite_path,
    run_suite,
    save_report,
)

EVAL_USAGE = (
    "用法: lank eval [suite|路径] [--task ID]... [--model NAME] [--keep] "
    "[--workdir DIR] [--json] [--no-save] | lank eval --list"
)


def format_report_text(report: Dict[str, Any],
                       comparison: Optional[Dict[str, Any]] = None,
                       saved_path: Any = None) -> str:
    """把评测报告渲染为终端可读文本（纯函数，方便测试与网页复用）"""
    lines: List[str] = []
    total = int(report.get("tasks_total", 0) or 0)
    passed = int(report.get("tasks_passed", 0) or 0)
    rate = float(report.get("pass_rate", 0.0) or 0.0)
    header = f"评测集: {report.get('suite', '')}"
    if report.get("model"):
        header += f"  |  模型: {report['model']}"
    lines.append(header)
    lines.append(
        f"任务: {total}  通过: {passed}/{total} ({rate * 100:.1f}%)  "
        f"耗时: {report.get('duration_s', 0)}s  "
        f"tokens: {report.get('total_tokens', 0)}"
        f"（输入 {report.get('prompt_tokens', 0)} / 输出 {report.get('completion_tokens', 0)}）"
    )
    if report.get("workspace_root"):
        lines.append(f"工作区产物保留于: {report['workspace_root']}")
    lines.append("任务明细:")
    for r in report.get("results") or []:
        mark = "PASS" if r.get("passed") else "FAIL"
        toks = (r.get("tokens") or {}).get("total_tokens", 0)
        dur_ms = r.get("duration_ms", 0)
        agent = "成功" if r.get("agent_success") else "未成功"
        line = (
            f"  [{mark}] {r.get('id', '')}  {dur_ms}ms  tokens={toks}  "
            f"agent={agent}"
        )
        if r.get("run_id"):
            line += f"  run={r['run_id']}"
        lines.append(line)
        for a in r.get("assertions") or []:
            amark = "ok" if a.get("ok") else "FAIL"
            lines.append(
                f"      [{amark}] {str(a.get('type', '')):17s} {a.get('detail', '')}"
            )
        if r.get("error"):
            lines.append(f"      error: {r['error']}")

    if comparison:
        prev_rate = float(comparison.get("prev_pass_rate", 0.0) or 0.0)
        delta = float(comparison.get("pass_rate_delta", 0.0) or 0.0)
        prev_tok = int(comparison.get("prev_total_tokens", 0) or 0)
        cur_tok = int(comparison.get("cur_total_tokens", 0) or 0)
        tok_delta = int(comparison.get("tokens_delta", 0) or 0)
        prev_dur = float(comparison.get("prev_duration_s", 0.0) or 0.0)
        cur_dur = float(comparison.get("cur_duration_s", 0.0) or 0.0)
        dur_delta = float(comparison.get("duration_delta_s", 0.0) or 0.0)
        lines.append(
            f"与上次对比（{comparison.get('prev_started_at', '?')}）: "
            f"通过率 {prev_rate * 100:.1f}% -> {rate * 100:.1f}% ({delta * 100:+.1f}pp) | "
            f"tokens {prev_tok} -> {cur_tok} ({tok_delta:+d}) | "
            f"耗时 {prev_dur}s -> {cur_dur}s ({dur_delta:+.1f}s)"
        )
        if comparison.get("prev_model") != comparison.get("cur_model"):
            lines.append(
                f"  模型变化: {comparison.get('prev_model') or '-'} -> "
                f"{comparison.get('cur_model') or '-'}"
            )
        if comparison.get("newly_passed"):
            lines.append(f"  新增通过: {', '.join(comparison['newly_passed'])}")
        if comparison.get("newly_failed"):
            lines.append(f"  新增失败: {', '.join(comparison['newly_failed'])}")
    if saved_path:
        lines.append(f"报告已保存: {saved_path}")
    return "\n".join(lines)


def _list_suites() -> int:
    seen = set()
    found = 0
    for root in evals_roots():
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.json")):
            if path.name in seen:
                continue
            seen.add(path.name)
            try:
                suite = load_suite(path)
            except Exception as e:
                print(f"  {path.name}: 无法读取（{e}）")
                continue
            found += 1
            desc = str(suite.get("description") or "").replace("\n", " ")
            print(f"  {path.stem:16s} {len(suite.get('tasks') or [])} 个任务  {desc}")
    if not found:
        print("未找到评测集文件（查找 ./evals 与仓库 evals/）")
        return 1
    print("用法: lank eval <名称> 运行对应评测集")
    return 0


def run_eval_command(args: List[str],
                     client_factory: Optional[Callable[[], Any]] = None) -> int:
    """处理 `lank eval` 子命令，返回退出码"""
    args = list(args or [])
    suite_ref = "smoke"
    model: Optional[str] = None
    task_ids: List[str] = []
    keep = False
    as_json = False
    no_save = False
    list_only = False
    workdir: Optional[str] = None
    positional: List[str] = []

    i = 0
    while i < len(args):
        a = args[i]
        if a == "--json":
            as_json = True
            i += 1
        elif a == "--keep":
            keep = True
            i += 1
        elif a == "--no-save":
            no_save = True
            i += 1
        elif a == "--list":
            list_only = True
            i += 1
        elif a in ("-h", "--help"):
            print(EVAL_USAGE)
            return 0
        elif a in ("--model", "--task", "--workdir"):
            if i + 1 >= len(args):
                print(f"{a} 需要一个参数")
                return 2
            val = args[i + 1]
            if a == "--model":
                model = val
            elif a == "--task":
                task_ids.append(val)
            else:
                workdir = val
            i += 2
        elif a.startswith("-"):
            print(f"未知参数: {a}\n{EVAL_USAGE}")
            return 2
        else:
            positional.append(a)
            i += 1

    if positional:
        if len(positional) > 1:
            print(EVAL_USAGE)
            return 2
        suite_ref = positional[0]

    if list_only:
        return _list_suites()

    try:
        suite_path = resolve_suite_path(suite_ref)
        suite = load_suite(suite_path)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as e:
        print(f"错误: {e}")
        return 2

    factory = client_factory
    if factory is None:
        try:
            from .ai_client import AIClient
            client = AIClient()
            ready, msg = client.is_ready()
            if not ready:
                print(f"错误: {msg}")
                return 1
            factory = lambda: client  # noqa: E731
        except ImportError as e:
            print(f"错误: 缺少依赖: {e}")
            return 1

    suite_name = str(suite.get("name") or "suite")
    previous = load_previous_report(suite_name)
    report = run_suite(
        suite, factory,
        task_ids=task_ids or None,
        work_root=workdir,
        cleanup=not keep,
        model=model,
    )
    report["suite_path"] = str(suite_path)
    comparison = compare_reports(previous, report) if previous else {}
    saved_path = None
    if not no_save:
        try:
            saved_path = save_report(report)
        except Exception as e:
            print(f"提示: 报告保存失败（不影响本次结果）: {e}")

    if as_json:
        print(json.dumps({"report": report, "comparison": comparison},
                         ensure_ascii=False, indent=2, default=str))
    else:
        print(format_report_text(report, comparison, saved_path))

    ok = int(report.get("tasks_passed", 0)) == int(report.get("tasks_total", 0))
    return 0 if ok else 1
