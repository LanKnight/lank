"""
kb_cli.py - `lank kb` 本地 RAG 知识库命令（纯标准库）

用法：
  lank kb ingest <path> [--title T] [--id ID] [--no-recursive]
  lank kb search <query> [--top-k N] [--json]
  lank kb list [--json]
  lank kb delete <doc_id>
  lank kb clear --yes
"""

import json
from typing import List

USAGE = """用法:
  lank kb ingest <path> [--title T] [--id ID] [--no-recursive]  导入文件/目录到知识库
  lank kb search <query> [--top-k N] [--json]                   检索并显示带引用的片段
  lank kb list [--json]                                         查看已入库文档
  lank kb delete <doc_id>                                       删除一个文档
  lank kb clear --yes                                           清空知识库
  lank kb eval <dataset.json> [--top-k N] [--json]              运行 RAG 检索评测（Hit/Recall/MRR/NDCG/拒答）

说明:
  - 知识库索引保存在 ~/.lank/kb/index.json（切块大小/重叠/条数见配置 kb_*）
  - 关键词检索（中文 2-gram + 英文词）默认可用；kb_vector_enabled 可叠加本地向量
  - 评测集格式见 lank/kb_eval.py 文件头（cases.question / expected_doc_ids / expected_keywords / answerable / thresholds）
"""


def run_kb_command(args: List[str]) -> int:
    from . import kb

    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    sub = args[0]
    rest = args[1:]

    if sub == "ingest":
        path = ""
        title = None
        doc_id = None
        recursive = True
        i = 0
        while i < len(rest):
            a = rest[i]
            if a == "--title" and i + 1 < len(rest):
                title = rest[i + 1]
                i += 2
                continue
            if a == "--id" and i + 1 < len(rest):
                doc_id = rest[i + 1]
                i += 2
                continue
            if a == "--no-recursive":
                recursive = False
                i += 1
                continue
            if a.startswith("-"):
                print(f"错误: 未知选项 {a}\n{USAGE}")
                return 2
            if not path:
                path = a
            i += 1
        if not path:
            print("错误: 请提供要导入的文件或目录路径\n" + USAGE)
            return 2
        try:
            summary = kb.ingest_path(path, title=title, doc_id=doc_id, recursive=recursive)
        except Exception as e:
            print(f"❌ 导入失败: {e}")
            return 1
        if "doc_count" in summary:
            print(f"✅ 已导入目录: {summary['path']} "
                  f"（{summary['doc_count']} 个文档 / {summary['chunks']} 个片段）")
            for d in summary["docs"]:
                print(f"  - 《{d['title']}》 doc_id={d['doc_id']} chunks={d['chunks']}")
            if summary.get("skipped"):
                print(f"  跳过 {len(summary['skipped'])} 个文件:")
                for s in summary["skipped"][:10]:
                    print(f"    - {s['file']}: {s['reason']}")
        else:
            note = "（覆盖更新）" if summary.get("replaced") else ""
            print(f"✅ 已入库: 《{summary['title']}》 {note} "
                  f"doc_id={summary['doc_id']} chunks={summary['chunks']} source={summary['source']}")
        return 0

    if sub == "search":
        query_parts: List[str] = []
        top_k = None
        as_json = False
        i = 0
        while i < len(rest):
            a = rest[i]
            if a == "--json":
                as_json = True
                i += 1
                continue
            if a == "--top-k" and i + 1 < len(rest):
                try:
                    top_k = int(rest[i + 1])
                except ValueError:
                    print("错误: --top-k 需要整数")
                    return 2
                i += 2
                continue
            query_parts.append(a)
            i += 1
        query = " ".join(query_parts).strip()
        if not query:
            print("错误: 请提供查询内容\n" + USAGE)
            return 2
        results = kb.search_kb(query, top_k=top_k)
        if as_json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            print(kb.format_search_results(query, results))
        return 0

    if sub == "list":
        if "--json" in rest:
            print(json.dumps(kb.list_docs(), ensure_ascii=False, indent=2))
            return 0
        docs = kb.list_docs()
        if not docs:
            print("知识库为空（用 lank kb ingest <path> 导入文档）")
            return 0
        total_chunks = sum(int(d.get("chunks") or 0) for d in docs)
        print(f"知识库共 {len(docs)} 个文档 / {total_chunks} 个片段:")
        for d in docs:
            print(f"- 《{d.get('title', '')}》 doc_id={d.get('doc_id', '')} "
                  f"chunks={d.get('chunks', 0)} source={d.get('source', '')}")
        return 0

    if sub == "delete":
        if not rest or rest[0].startswith("-"):
            print("错误: 请提供 doc_id\n" + USAGE)
            return 2
        ok = kb.delete_doc(rest[0])
        if ok:
            print(f"🗑️ 已删除文档: {rest[0]}")
            return 0
        print(f"错误: 未找到文档: {rest[0]}")
        return 1

    if sub == "clear":
        if "--yes" not in rest:
            print("⚠️ 清空知识库需要确认，请加 --yes：lank kb clear --yes")
            return 2
        counts = kb.clear_kb()
        print(f"🗑️ 知识库已清空（删除 {counts['docs']} 个文档 / {counts['chunks']} 个片段）")
        return 0

    if sub == "eval":
        from . import kb_eval
        path = ""
        top_k = None
        as_json = False
        i = 0
        while i < len(rest):
            a = rest[i]
            if a == "--json":
                as_json = True
                i += 1
                continue
            if a == "--top-k" and i + 1 < len(rest):
                try:
                    top_k = int(rest[i + 1])
                except ValueError:
                    print("错误: --top-k 需要整数")
                    return 2
                i += 2
                continue
            if a.startswith("-"):
                print(f"错误: 未知选项 {a}\n{USAGE}")
                return 2
            if not path:
                path = a
            i += 1
        if not path:
            print("错误: 请提供 RAG 评测集 JSON 路径\n" + USAGE)
            return 2
        try:
            report = kb_eval.evaluate_kb(path, top_k=top_k)
        except (FileNotFoundError, ValueError) as e:
            print(f"❌ 评测集错误: {e}")
            return 2
        if as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(kb_eval.format_kb_eval_text(report))
        return 0 if report["summary"].get("passed") else 1

    print(f"未知 kb 子命令: {sub}\n{USAGE}")
    return 2
