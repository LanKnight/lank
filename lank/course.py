"""
course.py - 闯关学习路线数据层 + 代码练习执行器（纯标准库）

内容来源（content/course/）：
  curriculum.json   6 章 14 关的路线编排（关卡元数据 / 八股题号 / 可视化类型 / 代码练习 / 源码对照）
  lessons/*.md      每关讲义（Markdown）
  exercises.json    代码练习（prompt / starter_code / tests / hints / solution）

对外能力：
  load_course_summary()   路线地图数据（章节、关卡摘要、段位、统计）
  get_level_detail(id)    单关详情（讲义、解析后的八股题、可视化类型、练习公开信息、来源与源码引用）
  get_exercise(id)        读取练习（含 solution，仅供“查看参考实现”）
  run_exercise(id, code)  在临时目录用子进程运行用户代码并逐条执行隐藏测试（超时 + 禁用危险调用）
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .logs import get_logger

logger = get_logger("course")

REPO_ROOT = Path(__file__).resolve().parent.parent
COURSE_DIR = REPO_ROOT / "content" / "course"
QUIZ_DIR = REPO_ROOT / "content" / "quiz"
CONCEPTS_DIR = REPO_ROOT / "content" / "concepts"
SOURCES_FILE = REPO_ROOT / "content" / "sources.json"

# 与 web/diagrams.js 中的 builder 一一对应
DIAGRAM_TYPES = {
    "workflow-vs-agent",
    "react-loop",
    "state-machine",
    "tool-loop",
    "context-budget",
    "memory-layers",
    "rag-pipeline",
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

EXERCISE_TIMEOUT = 6.0
MAX_CODE_CHARS = 20000
MAX_OUTPUT_CHARS = 2400
_RESULT_MARKER = "__LANK_TEST_RESULT__"

# 本地练习的模式黑名单：拦截文件/网络/进程与动态执行类调用（学习练习不需要）
FORBIDDEN_PATTERNS = [
    (r"\b(subprocess|socket|ctypes|shutil|urllib|requests|httpx|pathlib|multiprocessing)\b",
     "外部进程/网络/文件库"),
    (r"\bos\.(system|popen|remove|unlink|rmdir|removedirs|mkdir|makedirs|chdir|rename|"
     r"replace|exec\w*|spawn\w*|fork|kill|putenv|environ)\b", "操作系统调用"),
    (r"(?<![\w.])(open|eval|exec|compile|input|__import__)\s*\(", "文件读写或动态执行"),
    (r"\bsys\.(exit|modules)\b", "提前退出或模块注入"),
]


class CourseDataError(Exception):
    """课程数据（curriculum/exercises）格式或引用错误"""


# ── 基础读取 ──

def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_curriculum() -> Dict[str, Any]:
    """读取并校验 curriculum.json（含每关讲义内容）；数据不合法抛 CourseDataError"""
    path = COURSE_DIR / "curriculum.json"
    if not path.is_file():
        raise CourseDataError(f"缺少课程文件: {path}")
    try:
        data = _read_json(path)
    except (OSError, json.JSONDecodeError) as e:
        raise CourseDataError(f"课程文件解析失败: {e}") from e
    if not isinstance(data, dict):
        raise CourseDataError("curriculum.json 顶层必须是对象")

    chapters = data.get("chapters")
    levels = data.get("levels")
    if not isinstance(chapters, list) or not chapters:
        raise CourseDataError("curriculum.chapters 必须是非空列表")
    if not isinstance(levels, list) or not levels:
        raise CourseDataError("curriculum.levels 必须是非空列表")

    chapter_ids = set()
    for ch in chapters:
        if not isinstance(ch, dict) or not ch.get("id"):
            raise CourseDataError("章节缺少 id")
        if ch["id"] in chapter_ids:
            raise CourseDataError(f"章节 id 重复: {ch['id']}")
        chapter_ids.add(ch["id"])

    quiz_bank = load_quiz_bank()
    exercises = load_exercises()
    level_ids = set()
    for i, lv in enumerate(levels, 1):
        if not isinstance(lv, dict) or not lv.get("id"):
            raise CourseDataError(f"第 {i} 关缺少 id")
        lid = lv["id"]
        if lid in level_ids:
            raise CourseDataError(f"关卡 id 重复: {lid}")
        level_ids.add(lid)
        if lv.get("chapter") not in chapter_ids:
            raise CourseDataError(f"关卡 {lid} 的章节不存在: {lv.get('chapter')}")
        if lv.get("order") != i:
            raise CourseDataError(f"关卡 {lid} 的 order 应为 {i}")
        if lv.get("diagram") not in DIAGRAM_TYPES:
            raise CourseDataError(f"关卡 {lid} 使用了未实现的可视化类型: {lv.get('diagram')}")
        missing_q = [q for q in lv.get("quiz_ids", []) if q not in quiz_bank]
        if missing_q:
            raise CourseDataError(f"关卡 {lid} 引用了不存在的题目: {missing_q}")
        ex_id = lv.get("exercise")
        if ex_id and ex_id not in exercises:
            raise CourseDataError(f"关卡 {lid} 引用了不存在的代码练习: {ex_id}")
        concept = lv.get("concept")
        if concept and not (CONCEPTS_DIR / f"{concept}.md").is_file():
            raise CourseDataError(f"关卡 {lid} 引用了不存在的概念卡: {concept}")
        lesson_rel = str(lv.get("lesson") or "")
        lesson_path = COURSE_DIR / lesson_rel
        if not lesson_rel or not lesson_path.is_file():
            raise CourseDataError(f"关卡 {lid} 缺少讲义文件: {lesson_rel}")
        lv["lesson_markdown"] = lesson_path.read_text(encoding="utf-8", errors="replace")

    data["_quiz_bank"] = quiz_bank
    data["_exercises"] = exercises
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


# ── 路线地图 / 关卡详情 ──

def _level_tags(level: Dict[str, Any]) -> List[str]:
    tags = ["讲义", "可视化"]
    if level.get("quiz_ids"):
        tags.append("八股 x%d" % len(level["quiz_ids"]))
    if level.get("exercise"):
        tags.append("代码")
    return tags


def load_course_summary() -> Dict[str, Any]:
    """路线地图：章节 → 关卡摘要 + 段位 + 统计"""
    data = load_curriculum()
    by_chapter: Dict[str, List[Dict[str, Any]]] = {}
    public_levels: List[Dict[str, Any]] = []
    for lv in data["levels"]:
        summary = {
            "id": lv["id"],
            "order": lv["order"],
            "chapter": lv["chapter"],
            "title": lv.get("title", ""),
            "subtitle": lv.get("subtitle", ""),
            "xp": int(lv.get("xp", 0) or 0),
            "duration": lv.get("duration", ""),
            "diagram": lv.get("diagram", ""),
            "concept": lv.get("concept"),
            "tags": _level_tags(lv),
            "quiz_count": len(lv.get("quiz_ids", [])),
            "has_code": bool(lv.get("exercise")),
            "goals": list(lv.get("goals", [])),
        }
        public_levels.append(summary)
        by_chapter.setdefault(lv["chapter"], []).append(summary)

    chapters: List[Dict[str, Any]] = []
    for ch in data["chapters"]:
        ch_levels = by_chapter.get(ch["id"], [])
        chapters.append({
            "id": ch["id"],
            "no": ch.get("no", ""),
            "title": ch.get("title", ""),
            "subtitle": ch.get("subtitle", ""),
            "desc": ch.get("desc", ""),
            "level_ids": [x["id"] for x in ch_levels],
            "xp": sum(x["xp"] for x in ch_levels),
        })

    total_xp = sum(lv["xp"] for lv in public_levels)
    return {
        "version": data.get("version", "1.0"),
        "title": data.get("title", "闯关学习路线"),
        "subtitle": data.get("subtitle", ""),
        "intro": data.get("intro", ""),
        "ranks": data.get("ranks", []),
        "chapters": chapters,
        "levels": public_levels,
        "stats": {
            "levels": len(public_levels),
            "chapters": len(chapters),
            "total_xp": total_xp,
            "exercises": sum(1 for lv in public_levels if lv["has_code"]),
            "questions": len(data["_quiz_bank"]),
            "concepts": len(list(CONCEPTS_DIR.glob("*.md"))) if CONCEPTS_DIR.is_dir() else 0,
        },
    }


def get_level_detail(level_id: str) -> Dict[str, Any]:
    """单关完整详情；level_id 不存在抛 KeyError"""
    data = load_curriculum()
    levels = data["levels"]
    idx = next((i for i, lv in enumerate(levels) if lv["id"] == level_id), None)
    if idx is None:
        raise KeyError(level_id)
    lv = levels[idx]
    quiz_bank = data["_quiz_bank"]
    exercises = data["_exercises"]
    sources_map = load_sources_map()
    concepts_map = {}
    for p in sorted(CONCEPTS_DIR.glob("*.md")) if CONCEPTS_DIR.is_dir() else []:
        title = get_concept_title(p.stem)
        if title:
            concepts_map[p.stem] = title

    quiz: List[Dict[str, Any]] = []
    for qid in lv.get("quiz_ids", []):
        q = quiz_bank.get(qid)
        if not q:
            continue
        item = dict(q)
        item["conceptTitle"] = concepts_map.get(q.get("concept", ""), q.get("concept", ""))
        quiz.append(item)

    exercise = None
    if lv.get("exercise"):
        ex = exercises.get(lv["exercise"])
        if ex:
            exercise = {
                "id": ex.get("id", lv["exercise"]),
                "title": ex.get("title", ""),
                "language": ex.get("language", "python"),
                "prompt": ex.get("prompt", ""),
                "starter_code": ex.get("starter_code", ""),
                "hints": list(ex.get("hints", [])),
                "test_names": [t.get("name", f"测试 {i + 1}") for i, t in enumerate(ex.get("tests", []))],
                "timeout": float(ex.get("timeout", EXERCISE_TIMEOUT) or EXERCISE_TIMEOUT),
            }

    sources = []
    for sid in lv.get("sources", []):
        s = sources_map.get(sid)
        if s:
            sources.append({
                "id": sid,
                "title": s.get("title", sid),
                "url": s.get("url", ""),
                "author": s.get("author", ""),
            })

    chapter = next((c for c in data["chapters"] if c["id"] == lv["chapter"]), {})
    concept = None
    if lv.get("concept"):
        concept = {"slug": lv["concept"], "title": concepts_map.get(lv["concept"], lv["concept"])}

    return {
        "id": lv["id"],
        "order": lv["order"],
        "total_levels": len(levels),
        "chapter": {
            "id": chapter.get("id", ""),
            "no": chapter.get("no", ""),
            "title": chapter.get("title", ""),
            "subtitle": chapter.get("subtitle", ""),
        },
        "title": lv.get("title", ""),
        "subtitle": lv.get("subtitle", ""),
        "xp": int(lv.get("xp", 0) or 0),
        "duration": lv.get("duration", ""),
        "goals": list(lv.get("goals", [])),
        "lesson_markdown": lv["lesson_markdown"],
        "diagram": lv.get("diagram", ""),
        "concept": concept,
        "quiz": quiz,
        "exercise": exercise,
        "lank_refs": list(lv.get("lank_refs", [])),
        "interview_tip": lv.get("interview_tip", ""),
        "sources": sources,
        "prev_id": levels[idx - 1]["id"] if idx > 0 else None,
        "next_id": levels[idx + 1]["id"] if idx + 1 < len(levels) else None,
    }


# ── 代码练习执行器 ──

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
            return f"练习环境不允许{label}（检测到 `{snippet}`）—— 本练习只需要纯函数逻辑"
    return ""


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    text = str(text or "")
    if len(text) <= limit:
        return text
    return text[: limit - 40].rstrip() + "\n…（输出过长已截断）"


def _build_harness(tests: List[Dict[str, Any]]) -> str:
    """生成测试驱动脚本：导入 solution，逐条执行隐藏测试，最后打印 JSON 结果标记行"""
    payload = json.dumps(
        [{"name": t.get("name", ""), "code": t.get("code", "")} for t in tests],
        ensure_ascii=False,
    )
    return (
        "import json, sys, io, contextlib\n"
        "try:\n"
        "    sys.stdout.reconfigure(encoding='utf-8')\n"
        "    sys.stderr.reconfigure(encoding='utf-8')\n"
        "except Exception:\n"
        "    pass\n"
        f"TESTS = json.loads({payload!r})\n"
        f"MARKER = {_RESULT_MARKER!r}\n"
        "try:\n"
        "    import solution\n"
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
        "        results.append({'name': t['name'], 'ok': True, 'detail': ''})\n"
        "    except BaseException as exc:\n"
        "        results.append({'name': t['name'], 'ok': False, "
        "'detail': type(exc).__name__ + ': ' + str(exc)})\n"
        "sys.stdout.write('\\n' + MARKER + json.dumps({'results': results}, ensure_ascii=False) + '\\n')\n"
    )


def run_exercise(exercise_id: str, code: str, timeout: Optional[float] = None) -> Dict[str, Any]:
    """在临时目录运行练习代码与隐藏测试（未知练习抛 KeyError）

    返回：
      {exercise_id, passed, error, results:[{name, ok, detail}], stdout, stderr,
       duration_ms, expected_tests}
    """
    exercise = get_exercise(exercise_id)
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

    tmpdir = tempfile.mkdtemp(prefix="lank_exercise_")
    try:
        solution_file = Path(tmpdir) / "solution.py"
        harness_file = Path(tmpdir) / "run_tests.py"
        solution_file.write_text(code, encoding="utf-8")
        harness_file.write_text(_build_harness(tests), encoding="utf-8")
        env = {k: os.environ[k] for k in ("SYSTEMROOT", "PATH", "TEMP", "TMP") if k in os.environ}
        cmd = [sys.executable, "-E", "-s", "-B", "run_tests.py"]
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
            {"name": str(r.get("name", "")), "ok": bool(r.get("ok")), "detail": str(r.get("detail", ""))}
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
