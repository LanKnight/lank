# RAG 知识库

> 主题：检索增强生成 ｜ 难度：进阶 ｜ 关联代码：`lank/kb.py`、`lank/kb_eval.py`、`lank/tools/kb_tools.py`、`lank/kb_cli.py`、`lank/memory/vector.py`、`lank/agent/trace.py` ｜ 更新：2026-12-18

## 一句话

RAG（Retrieval-Augmented Generation）用「先检索外部证据、再让模型基于证据生成」来补模型知识过时、幻觉与私有数据缺口；工程上分**离线入库**与**在线检索生成**两段，效果由切块、检索、拼装、引用与评估共同决定。

## 核心要点

- **两阶段流程**：
  - 离线入库：加载文档 → 解析/清洗 → 切块 → （可选）Embedding → 建索引并保存文本与元数据（来源/标题/序号）。
  - 在线查询：查询理解/改写 → 检索候选 → （可选）Rerank → 拼装上下文（带编号与来源）→ 生成答案并要求按编号引用。
- **切块策略**：
  - 固定长度、按段落/标题、语义切块、父子块（小块检索、大块给上下文）等；
  - 块大小与 overlap 需要权衡：太小丢上下文与指代，太大噪声多、token 成本高、稀释注意力；
  - 保留 `doc_id / title / source / chunk_index` 等元数据，才能引用溯源与按来源过滤。
- **检索方式**：
  - 关键词/BM25：精确、可解释、零依赖，但不理解同义表达；
  - 向量检索：语义召回好，但可能不精确且依赖 embedding；
  - 混合检索（关键词 + 向量）常更稳，必要时加 Rerank 精排；
  - 设 top_k、分数阈值与「无命中则拒答」，不要硬编。
- **引用与数据边界**：给片段编号/来源并让模型引用 `[1]《标题》`；回答必须基于片段，证据不足要说明。检索内容来自外部文档，喂回模型时应按**不可信外部内容**处理，防间接提示词注入（lank 用 `<untrusted_tool_output>` 包裹）。
- **评估**：
  - 检索侧：Recall@k、命中率、MRR、NDCG；
  - 生成侧：忠实度（faithfulness）、答案相关性、引用准确率；
  - 用固定问答集回归，分别定位「检索没召回」还是「召回后生成错」。
- **工程细节**：索引原子写与并发锁；单文件大小上限、跳过大文件/二进制/隐藏依赖目录；可选向量后端不可用时自动降级关键词；trace 记录 query、命中数与 citations 供排查与网页展示。

## lank 代码对照

- `lank/kb.py`：
  - `chunk_text()`：段落优先合并 + 超长段落滑窗 + 相邻块重叠，块长不超过 `kb_chunk_size`（默认 800），重叠 `kb_chunk_overlap`（默认 120）；
  - `ingest_text / ingest_file / ingest_path`：写入 `~/.lank/kb/index.json`（`docs` + `chunks`，`atomic_write_json` + 线程锁）；同一 `doc_id` 覆盖更新；目录导入过滤文本后缀与隐藏/依赖目录、限制单文件 `kb_max_file_bytes`；
  - `search_kb()`：关键词覆盖率（英文词 + 中文 2-gram）+ 短语命中加权；`kb_vector_enabled=true` 且本地 fastembed 可用时按 `0.7*keyword + 0.3*semantic` 混合；返回 `doc_id / title / source / chunk_index / score / explain / text`；
  - `format_search_results()` 生成带 `[编号]《标题》` 与来源的引用文本；`list_docs / delete_doc / clear_kb` 管理文档。
- 工具（`lank/tools/kb_tools.py`，仅 ACT 阶段可用）：
  - `kb_ingest(path?, text?, title?, doc_id?)`：文件路径走工作区沙箱，越界抛 `WorkspaceSandboxError` → `sandbox_denied`；写入索引默认需确认（`approval="confirm"`）；
  - `kb_search(query, top_k?)`：`untrusted_output=True`，结果喂回模型前包裹不可信标记；
  - `kb_list()`：查看已入库文档。
- CLI（`lank/kb_cli.py`）：`lank kb ingest/search/list/delete/clear --yes`，支持 `--json`；`lank kb eval <dataset.json> [--top-k N] [--json]` 运行检索评测。
- 自动评测（`lank/kb_eval.py`）：固定问答集上计算 Hit@k、Recall@k、MRR、NDCG@k、片段关键词覆盖与拒答（无命中）准确率；支持 `thresholds` 阈值判定（不达标退出码 1）与失败归因（未检索到期望文档 / 拒答误召回）；样例格式见文件头。
- 可观测：入库写 trace `kb_ingest`，检索写 `kb_retrieve`（含 hits、top、citations），`lank runs show` 可回放。
- 明确边界：未实现 BM25/IDF、Rerank 模型、PDF/OCR 解析、多集合/多租户隔离；自动评测目前覆盖检索侧确定性指标，生成侧忠实度/引用准确率仍需 LLM-as-judge 或人工评测；定位是最小可跑、可离线验证的 RAG 教学实现。

## 常见误区与追问

- 「RAG 就是接一个向量数据库」——不是；切块、检索策略、上下文拼装、引用与评估同样决定上限。
- 「块切得越大信息越全越好？」——太大噪声多、贵且稀释注意力；太小丢上下文；通常按结构（段落/标题/代码块）切并加适量 overlap。
- 「检索到的内容就是事实」——文档可能过期、冲突或含恶意指令；要引用溯源、做可信度/权限控制并对不可信内容做边界标记。
- 「上了 RAG 就没有幻觉」——RAG 只是提供证据；仍需约束「证据不足就拒答」并评估忠实度与引用准确率。
- 追问：怎么判断该优化检索还是优化生成？——固定评测集同时看检索命中/Recall 与答案忠实度：命中低先改切块/检索/rerank，命中了仍答错再改提示词/生成模型。

## 参考来源

`yupi-ai-route`、`hello-agents`、`ms-agents-beginners`、`anthropic-context-engineering`
