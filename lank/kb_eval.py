"""
kb_eval.py - RAG 检索自动评测（固定问答集 + 客观指标）

支持两类用例：
  - answerable=true（默认当 expected_doc_ids 非空）：期望检索到指定文档，
    计算 Hit@k / Recall@k / MRR / NDCG@k，可选 expected_keywords 计算片段关键词覆盖
  - answerable=false：不可回答/拒答用例，期望检索结果为空（no_hit）

评测集 JSON：
  {
    "name": "kb-smoke",
    "top_k": 3,
    "thresholds": {"hit_rate": 0.8, "ndcg": 0.7, "unanswerable_accuracy": 1.0},
    "cases": [
      {"id": "q1", "question": "ReAct 规划有哪些阶段？",
       "expected_doc_ids": ["guide"], "expected_keywords": ["规划", "执行", "审核"]},
      {"id": "q2", "question": "完全无关的问题", "answerable": false}
    ]
  }

教学点：只看最终回答无法区分「检索没召回」和「召回后生成错」；
先固定问答集评估检索召回/排序，再评估生成忠实度与引用准确率。
"""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from .kb import search_kb


def load_dataset(path_or_obj: Any) -> Dict[str, Any]:
    """加载并校验评测集（路径或 dict；纯 list 视为 cases）"""
    if isinstance(path_or_obj, dict):
        data: Any = path_or_obj
    elif isinstance(path_or_obj, (list, tuple)):
        data = {"cases": list(path_or_obj)}
    else:
        p = Path(str(path_or_obj))
        if not p.exists():
            raise FileNotFoundError(f"评测集不存在: {p}")
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise ValueError(f"评测集不是合法 JSON: {e}") from e
    if isinstance(data, list):
        data = {"cases": data}
    if not isinstance(data, dict):
        raise ValueError("评测集必须是对象或用例数组")
    raw_cases = data.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("评测集必须包含非空 cases 数组")
    cases: List[Dict[str, Any]] = []
    for idx, raw in enumerate(raw_cases, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"case #{idx} 必须是对象")
        question = str(raw.get("question") or "").strip()
        if not question:
            raise ValueError(f"case #{idx} 缺少 question")
        exp_raw = raw.get("expected_doc_ids") or []
        if isinstance(exp_raw, str):
            exp_raw = [exp_raw]
        if not isinstance(exp_raw, list):
            raise ValueError(f"case #{idx} expected_doc_ids 必须是数组")
        expected_docs = [str(x).strip() for x in exp_raw if str(x).strip()]
        kw_raw = raw.get("expected_keywords") or []
        if isinstance(kw_raw, str):
            kw_raw = [kw_raw]
        if not isinstance(kw_raw, list):
            raise ValueError(f"case #{idx} expected_keywords 必须是数组")
        keywords = [str(x).strip() for x in kw_raw if str(x).strip()]
        answerable = raw.get("answerable")
        if answerable is None:
            answerable = bool(expected_docs)
        answerable = bool(answerable)
        if answerable and not expected_docs:
            raise ValueError(f"case #{idx} answerable=true 但缺少 expected_doc_ids")
        cases.append({
            "id": str(raw.get("id") or f"case-{idx}"),
            "question": question,
            "answerable": answerable,
            "expected_doc_ids": expected_docs,
            "expected_keywords": keywords,
        })
    thresholds = data.get("thresholds") if isinstance(data.get("thresholds"), dict) else {}
    return {
        "name": str(data.get("name") or "kb-eval"),
        "top_k": data.get("top_k"),
        "cases": cases,
        "thresholds": thresholds,
    }


def _ndcg(retrieved_docs: List[str], relevant: set, k: int) -> float:
    dcg = 0.0
    for i, doc_id in enumerate(retrieved_docs[:k]):
        if doc_id in relevant:
            dcg += 1.0 / math.log2(i + 2)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return (dcg / idcg) if idcg > 0 else 0.0


def _avg(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return round(sum(values) / len(values), 4)


def evaluate_kb(dataset: Any, top_k: Optional[int] = None) -> Dict[str, Any]:
    """运行 RAG 检索评测，返回 {summary, cases}"""
    ds = load_dataset(dataset)
    k = top_k if top_k is not None else (ds.get("top_k") or 5)
    try:
        k = max(1, min(int(k), 20))
    except (TypeError, ValueError):
        k = 5

    hits: List[float] = []
    recalls: List[float] = []
    mrrs: List[float] = []
    ndcgs: List[float] = []
    kw_scores: List[float] = []
    unanswers: List[float] = []
    failures: List[Dict[str, Any]] = []
    case_rows: List[Dict[str, Any]] = []

    for case in ds["cases"]:
        results = search_kb(case["question"], top_k=k)
        retrieved_docs: List[str] = []
        for r in results:
            doc_id = str(r.get("doc_id") or "")
            if doc_id and doc_id not in retrieved_docs:
                retrieved_docs.append(doc_id)
        row: Dict[str, Any] = {
            "id": case["id"],
            "question": case["question"],
            "answerable": case["answerable"],
            "expected_doc_ids": case["expected_doc_ids"],
            "retrieved": [
                {"doc_id": r.get("doc_id", ""), "title": r.get("title", ""),
                 "chunk_index": r.get("chunk_index", 0), "score": r.get("score", 0)}
                for r in results
            ],
            "metrics": {},
        }
        if case["answerable"]:
            expected = case["expected_doc_ids"]
            expected_set = set(expected)
            found_rank = next(
                (i + 1 for i, d in enumerate(retrieved_docs) if d in expected_set), 0
            )
            hit = 1.0 if found_rank else 0.0
            recall = len(expected_set & set(retrieved_docs)) / len(expected_set) if expected_set else 0.0
            mrr = (1.0 / found_rank) if found_rank else 0.0
            ndcg = _ndcg(retrieved_docs, expected_set, k)
            row["metrics"].update({
                "hit": hit,
                "recall": round(recall, 4),
                "mrr": round(mrr, 4),
                "ndcg": round(ndcg, 4),
            })
            hits.append(hit)
            recalls.append(recall)
            mrrs.append(mrr)
            ndcgs.append(ndcg)
            if case["expected_keywords"]:
                combined = "\n".join(str(r.get("text") or "") for r in results).lower()
                matched = [kw for kw in case["expected_keywords"] if kw.lower() in combined]
                coverage = len(matched) / len(case["expected_keywords"])
                row["metrics"]["keyword_coverage"] = round(coverage, 4)
                row["metrics"]["keywords_matched"] = matched
                kw_scores.append(coverage)
            if hit < 1.0:
                failures.append({
                    "id": case["id"],
                    "reason": "expected_doc_not_retrieved",
                    "expected_doc_ids": expected,
                    "retrieved_doc_ids": retrieved_docs,
                })
        else:
            no_hit = 1.0 if not results else 0.0
            row["metrics"]["no_hit"] = no_hit
            unanswers.append(no_hit)
            if no_hit < 1.0:
                failures.append({
                    "id": case["id"],
                    "reason": "unanswerable_false_positive",
                    "retrieved_doc_ids": retrieved_docs,
                })
        case_rows.append(row)

    summary: Dict[str, Any] = {
        "dataset": ds["name"],
        "top_k": k,
        "questions": len(case_rows),
        "answerable": len(hits),
        "unanswerable": len(unanswers),
        "hit_rate": _avg(hits),
        "recall": _avg(recalls),
        "mrr": _avg(mrrs),
        "ndcg": _avg(ndcgs),
        "keyword_coverage": _avg(kw_scores),
        "unanswerable_accuracy": _avg(unanswers),
    }
    failed_thresholds: List[Dict[str, Any]] = []
    for metric, threshold in ds["thresholds"].items():
        try:
            threshold_f = float(threshold)
        except (TypeError, ValueError):
            continue
        value = summary.get(metric)
        if value is None or float(value) + 1e-9 < threshold_f:
            failed_thresholds.append({
                "metric": metric, "threshold": threshold_f, "value": value,
            })
    summary["thresholds"] = ds["thresholds"]
    summary["failed_thresholds"] = failed_thresholds
    summary["passed"] = not failed_thresholds
    summary["failures"] = failures
    return {"summary": summary, "cases": case_rows}


def format_kb_eval_text(report: Dict[str, Any]) -> str:
    """终端可读的 RAG 评测报告"""
    s = report.get("summary") or {}
    lines = [
        f"RAG 检索评测: {s.get('dataset', '')}  top_k={s.get('top_k', 0)}  "
        f"题目 {s.get('questions', 0)}（可回答 {s.get('answerable', 0)} / 拒答 {s.get('unanswerable', 0)}）",
        "-" * 56,
    ]

    def pct(v):
        return f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "n/a"

    lines.append(f"Hit@k（命中率）: {pct(s.get('hit_rate'))}")
    lines.append(f"Recall@k: {pct(s.get('recall'))}")
    lines.append(f"MRR: {s.get('mrr') if s.get('mrr') is not None else 'n/a'}")
    lines.append(f"NDCG@k: {s.get('ndcg') if s.get('ndcg') is not None else 'n/a'}")
    if s.get("keyword_coverage") is not None:
        lines.append(f"片段关键词覆盖: {pct(s.get('keyword_coverage'))}")
    if s.get("unanswerable_accuracy") is not None:
        lines.append(f"拒答准确率（无命中）: {pct(s.get('unanswerable_accuracy'))}")
    failed = s.get("failed_thresholds") or []
    if s.get("thresholds"):
        if failed:
            lines.append("阈值: ❌ 未通过")
            for f in failed:
                lines.append(f"  - {f.get('metric')}: 实际 {f.get('value')} < 阈值 {f.get('threshold')}")
        else:
            lines.append("阈值: ✅ 全部通过")
    failures = s.get("failures") or []
    if failures:
        lines.append("失败用例:")
        for f in failures[:10]:
            if f.get("reason") == "expected_doc_not_retrieved":
                lines.append(
                    f"  - [{f.get('id')}] 未检索到期望文档 expected={f.get('expected_doc_ids')} "
                    f"retrieved={f.get('retrieved_doc_ids')}"
                )
            else:
                lines.append(
                    f"  - [{f.get('id')}] 拒答用例误召回 retrieved={f.get('retrieved_doc_ids')}"
                )
    return "\n".join(lines)
