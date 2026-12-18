"""
tools/kb_tools.py - 知识库工具（最小 RAG：kb_ingest / kb_search / kb_list）

kb_ingest 的文件路径走 file_ops 工作区沙箱（WorkspaceSandboxError 由
execute_tool 统一转成 ⛔ 拒绝并写 trace sandbox_denied）；
kb_search 结果按不可信外部内容标记后回填模型（untrusted_output=True）。
"""

from ..kb import (
    format_search_results,
    ingest_path,
    ingest_text,
    list_docs,
    search_kb,
)
from . import register_tool
from .errors import WorkspaceSandboxError


def kb_ingest(path: str = "", text: str = "", title: str = "", doc_id: str = "") -> str:
    """把文件/目录或一段文本导入知识库"""
    path = str(path or "").strip()
    text = str(text or "")
    title = str(title or "").strip()
    doc_id = str(doc_id or "").strip()
    try:
        if path:
            from .file_ops import _resolve_path
            resolved = _resolve_path(path)  # 工作区沙箱：越界抛 WorkspaceSandboxError
            summary = ingest_path(
                str(resolved), title=title or None, doc_id=doc_id or None,
            )
            if "doc_count" in summary:  # 目录
                lines = [
                    f"✅ 已导入目录: {summary['path']} "
                    f"（{summary['doc_count']} 个文档 / {summary['chunks']} 个片段）"
                ]
                for d in summary["docs"][:30]:
                    lines.append(f"  - 《{d['title']}》 ({d['doc_id']}, {d['chunks']} 片段)")
                if len(summary["docs"]) > 30:
                    lines.append(f"  ... 其余 {len(summary['docs']) - 30} 个文档省略")
                if summary.get("skipped"):
                    lines.append(f"  跳过 {len(summary['skipped'])} 个文件")
                return "\n".join(lines)
            note = "（覆盖更新）" if summary.get("replaced") else ""
            return (
                f"✅ 已入库: 《{summary['title']}》 {note} "
                f"(doc_id={summary['doc_id']}, {summary['chunks']} 个片段)"
            )
        if text.strip():
            summary = ingest_text(
                text, title=title or "未命名笔记", source="text",
                doc_id=doc_id or None,
            )
            note = "（覆盖更新）" if summary.get("replaced") else ""
            return (
                f"✅ 已入库文本: 《{summary['title']}》 {note} "
                f"(doc_id={summary['doc_id']}, {summary['chunks']} 个片段)"
            )
        return "错误: 请提供 path（工作区内文件/目录）或 text（文本内容）"
    except WorkspaceSandboxError:
        raise
    except Exception as e:
        return f"错误: 入库失败: {e}"


def kb_search(query: str, top_k: int = 0) -> str:
    """检索知识库并返回带引用编号的片段"""
    query = str(query or "").strip()
    if not query:
        return "错误: 查询内容为空"
    results = search_kb(query, top_k=top_k or None)
    return format_search_results(query, results)


def kb_list() -> str:
    """列出知识库中的文档"""
    docs = list_docs()
    if not docs:
        return "知识库为空（可用 kb_ingest 导入文件/文本）"
    total_chunks = sum(int(d.get("chunks") or 0) for d in docs)
    lines = [f"知识库共 {len(docs)} 个文档 / {total_chunks} 个片段:"]
    for d in docs:
        lines.append(
            f"- 《{d.get('title', '')}》 doc_id={d.get('doc_id', '')} "
            f"chunks={d.get('chunks', 0)} source={d.get('source', '')}"
        )
    return "\n".join(lines)


# ── 注册工具 ──

register_tool(
    name="kb_ingest",
    description=(
        "把工作区内的文件/目录或一段文本导入本地 RAG 知识库（切块建索引，供 kb_search 检索引用）"
    ),
    func=kb_ingest,
    parameters=[
        {"name": "path", "type": "string", "description": "文件或目录路径（工作区内；与 text 二选一）", "required": False},
        {"name": "text", "type": "string", "description": "直接入库的文本内容（与 path 二选一）", "required": False},
        {"name": "title", "type": "string", "description": "文档标题（可选）", "required": False},
        {"name": "doc_id", "type": "string", "description": "自定义文档 ID（可选；同 ID 覆盖更新）", "required": False},
    ],
    category="kb",
    danger_level=1,
    requires_approval=True,
    untrusted_output=False,
    idempotent=True,  # 同 doc_id 覆盖更新
)

register_tool(
    name="kb_search",
    description=(
        "检索本地 RAG 知识库，返回带编号/来源/打分的相关片段；回答时请按 [1]《标题》标注引用"
    ),
    func=kb_search,
    parameters=[
        {"name": "query", "type": "string", "description": "检索问题或关键词"},
        {"name": "top_k", "type": "integer", "description": "返回片段数（可选，默认配置 kb_top_k）", "required": False},
    ],
    category="kb",
    danger_level=0,
    untrusted_output=True,
    readonly=True,
)

register_tool(
    name="kb_list",
    description="列出本地 RAG 知识库中已入库的文档",
    func=kb_list,
    parameters=[],
    category="kb",
    danger_level=0,
    untrusted_output=False,
    readonly=True,
)
