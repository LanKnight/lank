"""
memory_cli.py - `lank memory` 命令实现（纯标准库）

  lank memory explain <查询> [--top-k N] [--json] [--full]

用于回答「为什么这条记忆被召回 / 为什么没被召回」「最终给模型注入了什么」：
  - 展示每个候选的得分与分量（相关性 / 关键词相关性 / 语义 / 新鲜度 / 重要性）
  - 展示各分区候选数、入选数、注入总字符与是否被上限截断
  - --json 输出完整结构（供网页记忆面板直接使用）
"""

import json
from typing import Any, Dict, List

MEMORY_USAGE = "用法: lank memory explain <查询> [--top-k N] [--json] [--full]"


def format_explain_text(explain: Dict[str, Any], show: int = 8,
                        full_text: bool = False) -> str:
    """把 explain_retrieval() 的结果渲染为终端可读文本"""
    lines: List[str] = []
    lines.append(f"记忆检索解释  query: {explain.get('query') or '(空)'}")
    weights = explain.get("weights") or {}
    lines.append(
        f"评分权重: 相关性 {weights.get('relevance', 0)} / "
        f"新鲜度 {weights.get('freshness', 0)} / "
        f"重要性 {weights.get('importance', 0)}"
    )
    if not explain.get("enabled", True):
        lines.append("记忆功能已关闭（memory_enabled=false），不会注入任何记忆。")
        return "\n".join(lines)

    sections = explain.get("sections") or {}
    titles = {
        "facts": "长期事实 / 画像",
        "summaries": "历史会话摘要",
        "procedures": "可复用流程（程序性记忆）",
    }
    for key in ("facts", "summaries", "procedures"):
        sec = sections.get(key) or {}
        items = sec.get("items") or []
        lines.append(
            f"[{titles[key]}] 候选 {sec.get('total', 0)}，入选 {sec.get('kept', 0)}"
        )
        if not items:
            lines.append("  (无)")
            continue
        for it in items[:show]:
            merged = dict(it)
            merged.update(it.get("explain") or {})
            score = merged.get("score")
            score_s = "-" if score is None else f"{float(score):.4f}"
            parts = [f"rel={merged.get('relevance', 0)}"]
            if "keyword_relevance" in merged:
                parts.append(f"kw={merged.get('keyword_relevance')}")
            if merged.get("semantic") is not None:
                parts.append(f"sem={merged.get('semantic')}")
            parts.append(f"fresh={merged.get('freshness', 0)}")
            parts.append(f"imp={merged.get('importance', 0)}")
            if key == "facts" and it.get("source"):
                parts.append(f"source={it.get('source')}")
            if key == "procedures":
                desc = (
                    f"{it.get('id', '')} 目标: {it.get('goal', '')}"
                    f"（用过{it.get('use_count', 1)}次）"
                )
            else:
                desc = f"{it.get('id', '')} {it.get('text', '')}"
            lines.append(
                f"  - score={score_s} ({', '.join(str(p) for p in parts)}) {desc}"
            )
        if len(items) > show:
            lines.append(f"  ... 其余 {len(items) - show} 条略（--json 查看全部）")

    ctx = explain.get("context") or {}
    trunc = "（已按上限截断）" if ctx.get("truncated") else ""
    lines.append(
        f"注入上下文: {ctx.get('chars', 0)}/{ctx.get('max_chars', 0)} 字符{trunc}"
    )
    text = ctx.get("text", "") or ""
    if text:
        if full_text or len(text) <= 600:
            lines.append("---- 注入文本 ----")
            lines.append(text)
        else:
            lines.append("---- 注入文本（前 600 字符，--full 查看全文）----")
            lines.append(text[:600] + "…")
    return "\n".join(lines)


def run_memory_command(args: List[str]) -> int:
    """处理 `lank memory` 子命令，返回退出码"""
    args = list(args or [])
    if not args:
        print(MEMORY_USAGE)
        return 2
    if args[0] in ("-h", "--help"):
        print(MEMORY_USAGE)
        return 0
    if args[0] != "explain":
        print(f"未知子命令: {args[0]}\n{MEMORY_USAGE}")
        return 2

    rest = args[1:]
    as_json = False
    full_text = False
    top_k = None
    query_parts: List[str] = []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--json":
            as_json = True
            i += 1
        elif a == "--full":
            full_text = True
            i += 1
        elif a == "--top-k":
            if i + 1 >= len(rest):
                print("--top-k 需要一个数字参数")
                return 2
            try:
                top_k = int(rest[i + 1])
            except ValueError:
                print("--top-k 需要一个数字参数")
                return 2
            i += 2
        elif a.startswith("-"):
            print(f"未知参数: {a}\n{MEMORY_USAGE}")
            return 2
        else:
            query_parts.append(a)
            i += 1

    query = " ".join(query_parts).strip()
    if not query:
        print("请提供查询词，例如: lank memory explain 架构设计")
        return 2

    from .memory import explain_retrieval
    data = explain_retrieval(query, top_k=top_k)
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str))
    else:
        print(format_explain_text(data, full_text=full_text))
    return 0
