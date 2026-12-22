"""
course.py - 项目搭建学习路线数据层 + 项目态代码练习执行器（纯标准库）

内容来源（content/course/）：
  curriculum.json     5 阶段 15 步的「从零搭建 mini-lank」路线（步骤元数据 / 八股题号 / 可视化 / 源码对照）
  project/            mini-lank 项目骨架（提供的只读框架文件：run.py、llm.py、prompts.py、errors.py 等）
  lessons/*.md        每步施工讲义（Markdown）
  exercises.json      14 个代码模块练习（prompt / target_file / starter_code / tests / hints / solution）

对外能力：
  load_course_summary()          搭建路线数据（项目树、阶段、步骤摘要、统计）
  get_step_detail(step_id)       单步详情（讲义、八股、可视化、练习公开信息、配套骨架文件、来源与源码引用）
  get_scaffold_file(path)        读取骨架提供的文件内容（只读）
  get_exercise(id)               读取练习（含 solution，仅供“查看参考实现”）
  run_exercise(id, code, files)  按项目态组装临时项目并运行隐藏测试（骨架 + 参考解 + 用户草稿覆盖 + 目标代码）
  export_project(files)          导出完整 mini-lank 项目 zip（未完成模块用参考实现补齐，并附 PROGRESS.md）
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from .logs import get_logger

logger = get_logger("course")

REPO_ROOT = Path(__file__).resolve().parent.parent
COURSE_DIR = REPO_ROOT / "content" / "course"
PROJECT_DIR = COURSE_DIR / "project"
QUIZ_DIR = REPO_ROOT / "content" / "quiz"
CONCEPTS_DIR = REPO_ROOT / "content" / "concepts"
SOURCES_FILE = REPO_ROOT / "content" / "sources.json"

# 与 web/diagrams.js 中的 builder 一一对应
DIAGRAM_TYPES = {
    "project-skeleton",
    "workflow-vs-agent",
    "react-loop",
    "state-machine",
    "tool-loop",
    "context-budget",
    "memory-layers",
    "rag-pipeline",
    "trace-flow",
    "budget-recovery",
    "security-layers",
    "api-resilience",
    "eval-loop",
    "protocol-map",
    "framework-map",
    "system-blueprint",
}

QUIZ_GROUP_TITLES = {
    "01-foundations": "Agent 基础与 ReAct / 规划",
    "02-tools-context": "工具调用与上下文工程",
    "03-memory-reliability": "记忆、可靠性与安全",
    "04-eval-protocols": "评测、协议与多智能体",
    "05-rag-api": "RAG 与模型接入工程",
    "06-career-interview": "框架对比与选型",
}

EXERCISE_TIMEOUT = 10.0
MAX_CODE_CHARS = 24000
MAX_OUTPUT_CHARS = 2400
MAX_USER_FILES = 40
_RESULT_MARKER = "__LANK_TEST_RESULT__"
_EXPORT_DIR_NAME = "mini-lank"
_STARTER_DONE_PREFIX = "### 你的实现"

# 项目态练习的代码检查：允许文件读写（读写工具/配置/导出本来就需要），
# 仍然拦截外部进程、网络、动态执行与破坏性操作系统调用；子进程跑在临时项目目录 + 超时隔离。
FORBIDDEN_PATTERNS = [
    (r"\b(subprocess|socket|ctypes|multiprocessing|urllib|requests|httpx|ftplib|smtplib|xmlrpc)\b",
     "外部进程/网络库"),
    (r"\bos\.(system|popen|execl\w*|execv\w*|spawn\w*|fork|kill|putenv|remove|unlink|rmdir|removedirs)\b",
     "危险的操作系统调用"),
    (r"(?<![\w.])(eval|exec|compile|__import__)\s*\(", "动态执行"),
    (r"(?<![\w.])input\s*\(", "交互输入"),
    (r"\bsys\.(exit|modules)\b", "提前退出或模块注入"),
]


class CourseDataError(Exception):
    """课程数据（curriculum/exercises/project）格式或引用错误"""


# ── 基础读取 ──

def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_project_scaffold() -> Dict[str, str]:
    """读取 content/course/project/ 下的骨架文件：{相对 POSIX 路径: 文本}"""
    files: Dict[str, str] = {}
    if not PROJECT_DIR.is_dir():
        return files
    for path in sorted(PROJECT_DIR.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(PROJECT_DIR).parts
        if any(p == "__pycache__" or p.startswith(".") for p in rel_parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        rel = "/".join(rel_parts)
        files[rel] = path.read_text(encoding="utf-8", errors="replace")
    return files


def load_exercises() -> Dict[str, Dict[str, Any]]:
    path = COURSE_DIR / "exercises.json"
    if not path.is_file():
        return {}
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError) as e:
        raise CourseDataError(f"exercises.json 解析失败: {e}") from e
    if not isinstance(data, dict):
        raise CourseDataError("exercises.json 顶层必须是对象")
    return data


def load_quiz_bank() -> Dict[str, Dict[str, Any]]:
    """题库索引：question_id -> 题目（附带 groupTitle / groupId）"""
    bank: Dict[str, Dict[str, Any]] = {}
    if not QUIZ_DIR.is_dir():
        return bank
    for path in sorted(QUIZ_DIR.glob("*.json")):
        try:
            data = _read_json(path)
        except (OSError, json.JSONDecodeError) as e:
            logger.warning("题库读取失败 %s: %s", path.name, e)
            continue
        if not isinstance(data, list):
            continue
        group_title = QUIZ_GROUP_TITLES.get(path.stem, path.stem)
        for q in data:
            if not isinstance(q, dict) or not q.get("id"):
                continue
            item = dict(q)
            item["groupId"] = path.stem
            item["groupTitle"] = group_title
            bank[str(q["id"])] = item
    return bank


def load_sources_map() -> Dict[str, Dict[str, Any]]:
    if not SOURCES_FILE.is_file():
        return {}
    try:
        data = _read_json(SOURCES_FILE)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, list):
        return {}
    return {str(s.get("id")): s for s in data if isinstance(s, dict) and s.get("id")}


def get_concept_title(slug: Optional[str]) -> Optional[str]:
    if not slug:
        return None
    path = CONCEPTS_DIR / f"{slug}.md"
    if not path.is_file():
        return None
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("# "):
                return line[2:].strip()
    except OSError:
        return None
    return slug


def _exercise_module(target_file: str) -> str:
    """minilank/tools/__init__.py -> minilank.tools；minilank/agent/loop.py -> minilank.agent.loop"""
    path = target_file[:-3] if target_file.endswith(".py") else target_file
    parts = [p for p in path.split("/") if p]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


# ── 课程校验 ──

def load_curriculum() -> Dict[str, Any]:
    """读取并校验 curriculum.json（含每步讲义内容）；数据不合法抛 CourseDataError"""
    path = COURSE_DIR / "curriculum.json"
    if not path.is_file():
        raise CourseDataError(f"缺少课程文件: {path}")
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError) as e:
        raise CourseDataError(f"课程文件解析失败: {e}") from e
    if not isinstance(data, dict):
        raise CourseDataError("curriculum.json 顶层必须是对象")

    stages = data.get("stages") or data.get("chapters")
    steps = data.get("steps") or data.get("levels")
    if not isinstance(stages, list) or not stages:
        raise CourseDataError("curriculum.stages 必须是非空列表")
    if not isinstance(steps, list) or not steps:
        raise CourseDataError("curriculum.steps 必须是非空列表")

    stage_ids = set()
    for st in stages:
        if not isinstance(st, dict) or not st.get("id"):
            raise CourseDataError("阶段缺少 id")
        if st["id"] in stage_ids:
            raise CourseDataError(f"阶段 id 重复: {st['id']}")
        stage_ids.add(st["id"])

    quiz_bank = load_quiz_bank()
    exercises = load_exercises()
    scaffold = load_project_scaffold()

    # 练习完整性 + 每个目标文件唯一
    targets: Dict[str, str] = {}
    for ex_id, ex in exercises.items():
        if not isinstance(ex, dict):
            raise CourseDataError(f"练习 {ex_id} 必须是对象")
        for field in ("target_file", "starter_code", "solution", "prompt"):
            if not str(ex.get(field) or "").strip():
                raise CourseDataError(f"练习 {ex_id} 缺少 {field}")
        if not ex.get("tests"):
            raise CourseDataError(f"练习 {ex_id} 缺少 tests")
        target = str(ex["target_file"])
        if target in targets:
            raise CourseDataError(f"练习 {ex_id} 与 {targets[target]} 的目标文件重复: {target}")
        if target in scaffold:
            raise CourseDataError(f"练习 {ex_id} 的目标文件不应出现在骨架里: {target}")
        targets[target] = ex_id

    project = data.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("tree"), list) or not project["tree"]:
        raise CourseDataError("curriculum.project.tree 必须是非空列表")

    step_ids = set()
    for i, st in enumerate(steps, 1):
        if not isinstance(st, dict) or not st.get("id"):
            raise CourseDataError(f"第 {i} 步缺少 id")
        sid = st["id"]
        if sid in step_ids:
            raise CourseDataError(f"步骤 id 重复: {sid}")
        step_ids.add(sid)
        if st.get("stage") not in stage_ids:
            raise CourseDataError(f"步骤 {sid} 的阶段不存在: {st.get('stage')}")
        if st.get("order") != i:
            raise CourseDataError(f"步骤 {sid} 的 order 应为 {i}")
        if st.get("diagram") not in DIAGRAM_TYPES:
            raise CourseDataError(f"步骤 {sid} 使用了未实现的可视化类型: {st.get('diagram')}")
        for extra in st.get("extra_diagrams") or []:
            if extra not in DIAGRAM_TYPES:
                raise CourseDataError(f"步骤 {sid} 使用了未实现的附加可视化类型: {extra}")
        missing_q = [q for q in st.get("quiz_ids", []) if q not in quiz_bank]
        if missing_q:
            raise CourseDataError(f"步骤 {sid} 引用了不存在的题目: {missing_q}")
        ex_id = st.get("exercise")
        target_file = st.get("file")
        if ex_id:
            if ex_id not in exercises:
                raise CourseDataError(f"步骤 {sid} 引用了不存在的代码练习: {ex_id}")
            if exercises[ex_id]["target_file"] != target_file:
                raise CourseDataError(
                    f"步骤 {sid} 的 file={target_file!r} 与练习 {ex_id} 的 target_file 不一致")
        elif target_file:
            raise CourseDataError(f"步骤 {sid} 声明了 file 但没有配置代码练习")
        concept = st.get("concept")
        if concept and not (CONCEPTS_DIR / f"{concept}.md").is_file():
            raise CourseDataError(f"步骤 {sid} 引用了不存在的概念卡: {concept}")
        for ref in st.get("read_files") or []:
            if ref not in scaffold:
                raise CourseDataError(f"步骤 {sid} 的 read_files 引用了不存在的骨架文件: {ref}")
        lesson_rel = str(st.get("lesson") or "")
        lesson_path = COURSE_DIR / lesson_rel
        if not lesson_rel or not lesson_path.is_file():
            raise CourseDataError(f"步骤 {sid} 缺少讲义文件: {lesson_rel}")
        st["lesson_markdown"] = lesson_path.read_text(encoding="utf-8", errors="replace")

    # 项目树校验
    seen_paths = set()
    mapped_steps = set()
    for item in project["tree"]:
        if not isinstance(item, dict) or not item.get("path"):
            raise CourseDataError("project.tree 条目缺少 path")
        p = str(item["path"])
        if p in seen_paths:
            raise CourseDataError(f"项目树路径重复: {p}")
        seen_paths.add(p)
        item_step = item.get("step")
        if item_step is not None:
            if item_step not in step_ids:
                raise CourseDataError(f"项目树 {p} 引用了不存在的步骤: {item_step}")
            mapped_steps.add(item_step)
            if p not in targets:
                raise CourseDataError(f"项目树 {p} 指向步骤 {item_step}，但它不是任何练习的目标文件")
        else:
            if p not in scaffold:
                raise CourseDataError(f"项目树 {p} 标记为骨架提供，但 content/course/project/ 里没有该文件")
    for target, ex_id in targets.items():
        if target not in seen_paths:
            raise CourseDataError(f"练习 {ex_id} 的目标文件 {target} 未登记到 project.tree")
    for st in steps:
        if st.get("file") and st["id"] not in mapped_steps:
            raise CourseDataError(f"步骤 {st['id']} 的目标文件未登记到 project.tree")

    data["stages"] = [
        {"id": s["id"], "no": s.get("no", ""), "title": s.get("title", ""),
         "subtitle": s.get("subtitle", ""), "desc": s.get("desc", "")}
        for s in stages
    ]
    data["steps"] = steps
    data["_quiz_bank"] = quiz_bank
    data["_exercises"] = exercises
    data["_scaffold"] = scaffold
    return data


# ── 路线地图 / 步骤详情 ──

def _step_tags(step: Dict[str, Any]) -> List[str]:
    if not step.get("exercise"):
        return ["讲义", "结构可视化", "面试串讲"]
    tags = ["施工说明", "结构可视化", "代码"]
    if step.get("quiz_ids"):
        tags.append("八股 x%d" % len(step["quiz_ids"]))
    return tags


def load_course_summary() -> Dict[str, Any]:
    """搭建路线：项目蓝图 + 阶段 → 步骤摘要 + 统计"""
    data = load_curriculum()
    steps_by_stage: Dict[str, List[Dict[str, Any]]] = {}
    public_steps: List[Dict[str, Any]] = []
    for st in data["steps"]:
        summary = {
            "id": st["id"],
            "order": st["order"],
            "stage": st["stage"],
            "title": st.get("title", ""),
            "subtitle": st.get("subtitle", ""),
            "goal": st.get("goal", ""),
            "file": st.get("file"),
            "file_action": st.get("file_action", ""),
            "duration": st.get("duration", ""),
            "diagram": st.get("diagram", ""),
            "concept": st.get("concept"),
            "tags": _step_tags(st),
            "quiz_count": len(st.get("quiz_ids", [])),
            "has_code": bool(st.get("exercise")),
            "exercise_id": st.get("exercise"),
            "outputs": list(st.get("outputs", [])),
        }
        public_steps.append(summary)
        steps_by_stage.setdefault(st["stage"], []).append(summary)

    stages: List[Dict[str, Any]] = []
    for stage in data["stages"]:
        s_steps = steps_by_stage.get(stage["id"], [])
        stages.append({
            "id": stage["id"],
            "no": stage.get("no", ""),
            "title": stage.get("title", ""),
            "subtitle": stage.get("subtitle", ""),
            "desc": stage.get("desc", ""),
            "step_ids": [x["id"] for x in s_steps],
            "code_steps": sum(1 for x in s_steps if x["has_code"]),
        })

    project = data["project"]
    files: List[Dict[str, Any]] = []
    for item in project["tree"]:
        p = str(item["path"])
        step = item.get("step")
        files.append({
            "path": p,
            "role": item.get("role", ""),
            "step": step,
            "provided": step is None,
            "exists": (p in data["_scaffold"]) if step is None else False,
        })

    return {
        "version": data.get("version", "2.0"),
        "title": data.get("title", "从零搭建 mini-lank"),
        "subtitle": data.get("subtitle", ""),
        "intro": data.get("intro", ""),
        "project": {
            "name": project.get("name", "mini-lank"),
            "package": project.get("package", "minilank"),
            "root": project.get("root", "mini-lank"),
            "desc": project.get("desc", ""),
            "files": files,
        },
        "stages": stages,
        "steps": public_steps,
        "stats": {
            "steps": len(public_steps),
            "stages": len(stages),
            "code_steps": sum(1 for s in public_steps if s["has_code"]),
            "questions": len(data["_quiz_bank"]),
            "concepts": len(list(CONCEPTS_DIR.glob("*.md"))) if CONCEPTS_DIR.is_dir() else 0,
            "modules": len(data["_exercises"]),
            "provided_files": sum(1 for f in files if f["provided"]),
            "tests": sum(len(ex.get("tests") or []) for ex in data["_exercises"].values()),
        },
    }


def get_step_detail(step_id: str) -> Dict[str, Any]:
    """单步完整详情；step_id 不存在抛 KeyError"""
    data = load_curriculum()
    steps = data["steps"]
    idx = next((i for i, st in enumerate(steps) if st["id"] == step_id), None)
    if idx is None:
        raise KeyError(step_id)
    st = steps[idx]
    quiz_bank = data["_quiz_bank"]
    exercises = data["_exercises"]
    scaffold = data["_scaffold"]
    sources_map = load_sources_map()

    concepts_map: Dict[str, str] = {}
    if CONCEPTS_DIR.is_dir():
        for p in sorted(CONCEPTS_DIR.glob("*.md")):
            title = get_concept_title(p.stem)
            if title:
                concepts_map[p.stem] = title

    quiz: List[Dict[str, Any]] = []
    for qid in st.get("quiz_ids", []):
        q = quiz_bank.get(qid)
        if not q:
            continue
        item = dict(q)
        item["conceptTitle"] = concepts_map.get(q.get("concept", ""), q.get("concept", ""))
        quiz.append(item)

    exercise = None
    if st.get("exercise"):
        ex = exercises.get(st["exercise"])
        if ex:
            exercise = {
                "id": ex.get("id", st["exercise"]),
                "title": ex.get("title", ""),
                "language": ex.get("language", "python"),
                "file": ex.get("target_file", st.get("file")),
                "target_file": ex.get("target_file", st.get("file")),
                "module": _exercise_module(ex.get("target_file", "")),
                "prompt": ex.get("prompt", ""),
                "starter_code": ex.get("starter_code", ""),
                "hints": list(ex.get("hints", [])),
                "test_names": [t.get("name", f"测试 {i + 1}") for i, t in enumerate(ex.get("tests", []))],
                "timeout": float(ex.get("timeout", EXERCISE_TIMEOUT) or EXERCISE_TIMEOUT),
            }

    sources = []
    for sid in st.get("sources", []):
        s = sources_map.get(sid)
        if s:
            sources.append({
                "id": sid,
                "title": s.get("title", sid),
                "url": s.get("url", ""),
                "author": s.get("author", ""),
            })

    stage = next((c for c in data["stages"] if c["id"] == st["stage"]), {})
    concept = None
    if st.get("concept"):
        concept = {"slug": st["concept"], "title": concepts_map.get(st["concept"], st["concept"])}

    read_files = [{"path": p, "content": scaffold[p]} for p in (st.get("read_files") or []) if p in scaffold]

    return {
        "id": st["id"],
        "order": st["order"],
        "total_steps": len(steps),
        "stage": {
            "id": stage.get("id", ""),
            "no": stage.get("no", ""),
            "title": stage.get("title", ""),
            "subtitle": stage.get("subtitle", ""),
        },
        "title": st.get("title", ""),
        "subtitle": st.get("subtitle", ""),
        "goal": st.get("goal", ""),
        "file": st.get("file"),
        "file_action": st.get("file_action", ""),
        "outputs": list(st.get("outputs", [])),
        "duration": st.get("duration", ""),
        "is_code": bool(exercise),
        "lesson_markdown": st["lesson_markdown"],
        "diagram": st.get("diagram", ""),
        "extra_diagrams": list(st.get("extra_diagrams", [])),
        "concept": concept,
        "quiz": quiz,
        "exercise": exercise,
        "read_files": read_files,
        "lank_refs": list(st.get("lank_refs", [])),
        "interview_tip": st.get("interview_tip", ""),
        "sources": sources,
        "prev_id": steps[idx - 1]["id"] if idx > 0 else None,
        "next_id": steps[idx + 1]["id"] if idx + 1 < len(steps) else None,
    }


# 兼容旧命名
get_level_detail = get_step_detail


def get_scaffold_file(path: str) -> Dict[str, Any]:
    """读取骨架提供的只读文件内容；不存在或不是骨架文件抛 KeyError"""
    data = load_curriculum()
    scaffold = data["_scaffold"]
    allowed = {str(item["path"]) for item in data["project"]["tree"] if item.get("step") is None}
    if not path or path not in scaffold or path not in allowed:
        raise KeyError(path)
    return {"path": path, "content": scaffold[path]}


# ── 项目组装 / 导出 ──

def _sanitize_user_files(files: Optional[Dict[str, Any]], exercises: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    """校验并复制前端传来的用户草稿：只允许练习目标文件，限制数量与大小"""
    if not files:
        return {}
    if not isinstance(files, dict):
        raise ValueError("files 必须是 {文件路径: 代码} 的字典")
    if len(files) > MAX_USER_FILES:
        raise ValueError("files 数量过多")
    allowed = {ex["target_file"]: ex_id for ex_id, ex in exercises.items()}
    clean: Dict[str, str] = {}
    for path, content in files.items():
        if not isinstance(path, str) or path not in allowed:
            raise ValueError(f"未知项目文件: {path}")
        if not isinstance(content, str):
            raise ValueError(f"文件内容必须是字符串: {path}")
        if len(content) > MAX_CODE_CHARS:
            raise ValueError(f"文件内容过长（最多 {MAX_CODE_CHARS} 字符）: {path}")
        clean[path] = content
    return clean


def build_project_tree(files: Optional[Dict[str, Any]] = None, *,
                       target_id: Optional[str] = None, code: Optional[str] = None) -> Dict[str, str]:
    """组装一份完整项目（{相对路径: 文本}）：

    骨架文件 + 所有练习的参考实现（保证可运行） + 用户草稿覆盖 + 本次运行的目标代码。
    返回 dict 按路径排序。
    """
    data = load_curriculum()
    exercises = data["_exercises"]
    tree: Dict[str, str] = dict(data["_scaffold"])
    for ex in exercises.values():
        tree[ex["target_file"]] = ex["solution"]
    for path, content in _sanitize_user_files(files, exercises).items():
        tree[path] = content
    if target_id is not None:
        if target_id not in exercises:
            raise KeyError(target_id)
        tree[exercises[target_id]["target_file"]] = code or ""
    return {k: tree[k] for k in sorted(tree)}


def export_project(files: Optional[Dict[str, Any]] = None) -> bytes:
    """导出可运行的 mini-lank 项目 zip（bytes）。未提交的模块用参考实现补齐，并写入 PROGRESS.md"""
    data = load_curriculum()
    exercises = data["_exercises"]
    user_files = _sanitize_user_files(files, exercises)
    tree = build_project_tree(user_files)

    lines = [
        "# mini-lank 搭建进度",
        "",
        "- 由 lank 学习网页「从零搭建 mini-lank」导出；未完成的模块已用参考实现补齐，项目可直接运行。",
        "- 运行离线演示：`python run.py --demo`（会在当前目录生成 `demo_workspace/notes/result.txt`）。",
        "",
        "| 模块文件 | 来源 |",
        "|---|---|",
    ]
    for ex in sorted(exercises.values(), key=lambda e: e["target_file"]):
        target = ex["target_file"]
        source = "你的实现" if target in user_files else "参考实现补齐"
        lines.append(f"| `{target}` | {source} |")
    progress = "\n".join(lines) + "\n"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel, content in tree.items():
            zf.writestr(f"{_EXPORT_DIR_NAME}/{rel}", content)
        zf.writestr(f"{_EXPORT_DIR_NAME}/PROGRESS.md", progress)
    return buf.getvalue()


# ── 代码练习执行器（项目态） ──

def get_exercise(exercise_id: str) -> Dict[str, Any]:
    exercises = load_exercises()
    if exercise_id not in exercises:
        raise KeyError(exercise_id)
    return exercises[exercise_id]


def check_code_policy(code: str) -> str:
    """返回违规说明；无违规则返回空字符串"""
    for pattern, label in FORBIDDEN_PATTERNS:
        m = re.search(pattern, code)
        if m:
            snippet = m.group(0).strip()
            return f"练习环境不允许{label}（检测到 `{snippet}`）—— 本练习只需要完成这个模块本身"
    return ""


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    text = str(text or "")
    if len(text) <= limit:
        return text
    return text[: limit - 40].rstrip() + "\n…（输出过长已截断）"


def _build_harness(module_name: str, tests: List[Dict[str, Any]]) -> str:
    """生成测试驱动脚本：按模块路径导入目标文件，逐条执行断言，最后打印 JSON 结果标记行"""
    payload = json.dumps(
        [{"name": t.get("name", ""), "code": t.get("code", ""), "hint": t.get("hint", "")} for t in tests],
        ensure_ascii=False,
    )
    return (
        "import json, sys, io, contextlib, importlib\n"
        "try:\n"
        "    sys.stdout.reconfigure(encoding='utf-8')\n"
        "    sys.stderr.reconfigure(encoding='utf-8')\n"
        "except Exception:\n"
        "    pass\n"
        f"TESTS = json.loads({payload!r})\n"
        f"MARKER = {_RESULT_MARKER!r}\n"
        f"TARGET = {module_name!r}\n"
        "try:\n"
        "    solution = importlib.import_module(TARGET)\n"
        "except BaseException as exc:\n"
        "    sys.stdout.write('\\n' + MARKER + json.dumps("
        "{'fatal': type(exc).__name__ + ': ' + str(exc)}, ensure_ascii=False) + '\\n')\n"
        "    raise SystemExit(0)\n"
        "results = []\n"
        "for t in TESTS:\n"
        "    ns = {'solution': solution, '__name__': 'lank_exercise_test'}\n"
        "    try:\n"
        "        with contextlib.redirect_stdout(io.StringIO()):\n"
        "            exec(compile(t['code'], '<test>', 'exec'), ns)\n"
        "        results.append({'name': t['name'], 'ok': True, 'detail': '', 'hint': ''})\n"
        "    except BaseException as exc:\n"
        "        results.append({'name': t['name'], 'ok': False, "
        "'detail': type(exc).__name__ + ': ' + str(exc), 'hint': t.get('hint', '')})\n"
        "sys.stdout.write('\\n' + MARKER + json.dumps({'results': results}, ensure_ascii=False) + '\\n')\n"
    )


def run_exercise(exercise_id: str, code: str, files: Optional[Dict[str, str]] = None,
                 timeout: Optional[float] = None) -> Dict[str, Any]:
    """在临时项目里运行目标模块与隐藏测试（未知练习抛 KeyError）

    files 是其他模块的用户草稿 {相对路径: 代码}，用于让依赖模块的测试跑在用户自己的实现上；
    没有提供的模块会用参考实现补齐。

    返回：
      {exercise_id, passed, error, results:[{name, ok, detail}], stdout, stderr,
       duration_ms, expected_tests}
    """
    data = load_curriculum()
    exercises = data["_exercises"]
    if exercise_id not in exercises:
        raise KeyError(exercise_id)
    exercise = exercises[exercise_id]
    tests = exercise.get("tests") or []
    limit = float(timeout if timeout is not None else (exercise.get("timeout") or EXERCISE_TIMEOUT))
    limit = max(0.2, min(limit, 30.0))
    started = time.time()

    base = {
        "exercise_id": exercise_id,
        "passed": False,
        "error": "",
        "results": [],
        "stdout": "",
        "stderr": "",
        "duration_ms": 0,
        "expected_tests": len(tests),
    }
    if not isinstance(code, str) or not code.strip():
        base["error"] = "代码不能为空"
        return base
    if len(code) > MAX_CODE_CHARS:
        base["error"] = f"代码过长（最多 {MAX_CODE_CHARS} 字符）"
        return base
    policy_error = check_code_policy(code)
    if policy_error:
        base["error"] = policy_error
        return base

    try:
        tree = build_project_tree(files, target_id=exercise_id, code=code)
    except ValueError as e:
        base["error"] = str(e)
        return base

    tmpdir = tempfile.mkdtemp(prefix="lank_exercise_")
    try:
        for rel, content in tree.items():
            target_path = Path(tmpdir) / rel
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(content, encoding="utf-8")
        module_name = _exercise_module(exercise["target_file"])
        harness_path = Path(tmpdir) / "_lank_harness.py"
        harness_path.write_text(_build_harness(module_name, tests), encoding="utf-8")
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ}
        cmd = [sys.executable, "-E", "-s", "-B", "_lank_harness.py"]
        creationflags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        try:
            proc = subprocess.run(
                cmd, cwd=tmpdir, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=limit, env=env,
                creationflags=creationflags,
            )
            raw_out = proc.stdout or ""
            raw_err = proc.stderr or ""
        except subprocess.TimeoutExpired as e:
            out = e.stdout or ""
            err = e.stderr or ""
            if isinstance(out, bytes):
                out = out.decode("utf-8", errors="replace")
            if isinstance(err, bytes):
                err = err.decode("utf-8", errors="replace")
            base["stderr"] = _truncate(err)
            base["stdout"] = _truncate(out)
            base["error"] = f"运行超时（超过 {limit:g} 秒），检查是否有死循环或无法结束的等待"
            return base

        parsed: Dict[str, Any] = {}
        clean_lines = []
        for line in raw_out.splitlines():
            if _RESULT_MARKER in line:
                tail = line.split(_RESULT_MARKER, 1)[1]
                try:
                    parsed = json.loads(tail)
                except json.JSONDecodeError:
                    parsed = {}
            else:
                clean_lines.append(line)
        base["stdout"] = _truncate("\n".join(clean_lines).strip())
        base["stderr"] = _truncate(raw_err)

        if parsed.get("fatal"):
            base["error"] = "代码运行失败: " + str(parsed["fatal"])
            return base
        results = parsed.get("results")
        if not isinstance(results, list):
            detail = (raw_err or raw_out).strip()
            base["error"] = "测试进程未返回结果" + (f": {_truncate(detail, 300)}" if detail else "")
            return base
        base["results"] = [
            {"name": str(r.get("name", "")), "ok": bool(r.get("ok")), "detail": str(r.get("detail", "")),
             "hint": "" if r.get("ok") else str(r.get("hint", ""))}
            for r in results if isinstance(r, dict)
        ]
        base["passed"] = bool(tests) and len(base["results"]) == len(tests) \
            and all(r["ok"] for r in base["results"])
        if not tests:
            base["error"] = "该练习没有配置测试"
        elif len(base["results"]) != len(tests):
            base["error"] = "测试结果数量不匹配（可能进程提前退出）"
        return base
    finally:
        base["duration_ms"] = int((time.time() - started) * 1000)
        shutil.rmtree(tmpdir, ignore_errors=True)
