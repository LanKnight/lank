"""
skills.py - Skill 式可复用流程（SKILL.md + 渐进式披露，P2）

定位：与「程序性记忆」互补——
  - 程序性记忆：Agent 成功任务后自动沉淀的简化步骤流程（procedures.json）
  - Skill：用户/团队显式编写的可复用操作指引（Markdown + 可选 frontmatter）

标准做法（Agent Skills 风格）：
  1. 启动时只把「技能索引」（名称 + 一句话描述）放进系统提示词（低成本）；
  2. 模型判断需要时调用 `load_skill(name)` 读取完整流程（渐进式披露）；
  3. 完整正文有字符上限（skill_max_chars），防把超长技能灌爆上下文。

目录布局：~/.lank/skills/<技能名>/SKILL.md（兼容 skill.md / SKILL.markdown）
frontmatter 简单解析（不依赖 PyYAML）：
  ---
  name: paper-analysis
  description: 论文精读与复现分析流程，需要分析学术论文时使用
  tags: research, paper
  ---
  # 正文（流程步骤 / 检查清单 / 输出模板...）

安全：技能名仅允许字母数字/中文/_/-，路径解析后必须仍在 SKILLS_DIR 内（防路径穿越/符号链接逃逸）；
读取失败/损坏的技能跳过，不影响主流程。
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_config
from .logs import get_logger

logger = get_logger("skills")

SKILLS_DIR = Path.home() / ".lank" / "skills"
SKILL_FILENAMES = ("SKILL.md", "skill.md", "SKILL.markdown")
_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9\u4e00-\u9fff_-]{1,64}$")
_MAX_SKILL_FILE_BYTES = 256 * 1024


def _config_int(key: str, default: int) -> int:
    try:
        return int(get_config(key, default))
    except (TypeError, ValueError):
        return default


def skills_enabled() -> bool:
    try:
        return bool(get_config("skills_enabled", True))
    except Exception:
        return True


def valid_skill_name(name: str) -> bool:
    return bool(_SKILL_NAME_RE.match(str(name or "").strip()))


def parse_skill_text(text: str, default_name: str = "skill") -> Dict[str, Any]:
    """解析 SKILL.md 文本：frontmatter 的 description/tags + 正文 body

    name 以目录名为准（default_name），frontmatter 的 name 仅作显示参考
    （存在 meta_name 中），避免目录名与声明不一致造成加载歧义。
    """
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    meta: Dict[str, str] = {}
    body = raw.strip()
    if raw.startswith("---\n"):
        end = raw.find("\n---", 4)
        if end != -1:
            header = raw[4:end]
            body = raw[end + 4:].lstrip("\n").strip()
            for line in header.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip().lower()
                val = value.strip().strip('"').strip("'")
                if key in ("name", "description", "tags"):
                    meta[key] = val
    tags_raw = meta.get("tags", "")
    if tags_raw.startswith("[") and tags_raw.endswith("]"):
        tags_raw = tags_raw[1:-1]
    tags = [t.strip() for t in re.split(r"[,\s]+", tags_raw) if t.strip()]
    description = meta.get("description", "").strip()
    if not description:
        for line in body.splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                description = s[:160]
                break
    return {
        "name": str(default_name),
        "description": description,
        "tags": tags,
        "body": body,
        "meta_name": meta.get("name", "").strip(),
    }


def _skill_file(name: str) -> Optional[Path]:
    """定位技能文件并校验仍在 SKILLS_DIR 内（防路径穿越/符号链接逃逸）"""
    if not valid_skill_name(name):
        return None
    base = SKILLS_DIR
    try:
        base_real = Path(os.path.realpath(str(base)))
    except OSError:
        return None
    for filename in SKILL_FILENAMES:
        candidate = base / name / filename
        try:
            if not candidate.is_file():
                continue
            real = Path(os.path.realpath(str(candidate)))
            if os.path.commonpath([str(real), str(base_real)]) != str(base_real):
                logger.warning("技能路径越界，已忽略: %s", candidate)
                return None
            return real
        except (OSError, ValueError):
            continue
    return None


_MANIFEST_NAMES = {"skill.md", "skill.markdown"}


def _list_skill_references(directory: Path, manifest_path: Path) -> List[str]:
    """列出技能目录下的附带引用文件（相对路径，跳过隐藏/清单文件，限制数量）"""
    refs: List[str] = []
    try:
        base_real = Path(os.path.realpath(str(directory)))
    except OSError:
        return refs
    for root, dirs, files in os.walk(directory, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            path = Path(root) / fn
            try:
                real = Path(os.path.realpath(str(path)))
                if os.path.commonpath([str(real), str(base_real)]) != str(base_real):
                    continue
                if real == manifest_path:
                    continue
                rel = path.relative_to(directory).as_posix()
            except (OSError, ValueError):
                continue
            if rel.lower() in _MANIFEST_NAMES:
                continue
            refs.append(rel)
            if len(refs) >= 50:
                return refs
    return sorted(refs)


def get_skill_reference(name: str, reference: str) -> Optional[Dict[str, Any]]:
    """读取技能目录下的附带引用文件（二级按需加载；防路径穿越与符号链接逃逸）"""
    if not valid_skill_name(name):
        return None
    ref_raw = str(reference or "").strip().replace("\\", "/")
    if not ref_raw or ref_raw.startswith("/") or re.match(r"^[A-Za-z]:", ref_raw):
        return None
    rel = Path(ref_raw)
    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
        return None
    if rel.as_posix().lower() in _MANIFEST_NAMES:
        return None
    directory = SKILLS_DIR / name
    if not directory.is_dir():
        return None
    try:
        base_real = Path(os.path.realpath(str(directory)))
        candidate = directory / rel
        if not candidate.is_file():
            return None
        real = Path(os.path.realpath(str(candidate)))
        if os.path.commonpath([str(real), str(base_real)]) != str(base_real):
            logger.warning("技能引用路径越界，已拒绝: %s/%s", name, ref_raw)
            return None
        if real.stat().st_size > _MAX_SKILL_FILE_BYTES:
            logger.warning("技能引用文件过大已拒绝: %s", real)
            return None
        raw = real.read_bytes()
        if b"\x00" in raw[:1024]:
            return None
        text = raw.decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return None
    return {
        "name": name,
        "reference": rel.as_posix(),
        "path": str(real),
        "text": text,
        "chars": len(text),
    }


def format_skill_reference(ref: Dict[str, Any]) -> str:
    """格式化技能引用文件文本"""
    return (
        f"# 技能引用: {ref.get('name', '')}/{ref.get('reference', '')}\n"
        f"路径: {ref.get('path', '')}\n"
        f"{'-' * 40}\n"
        f"{str(ref.get('text') or '').strip()}"
    )


def _read_skill_dir(directory: Path) -> Optional[Dict[str, Any]]:
    name = directory.name
    if not valid_skill_name(name):
        return None
    path = _skill_file(name)
    if path is None:
        return None
    try:
        if path.stat().st_size > _MAX_SKILL_FILE_BYTES:
            logger.warning("技能文件过大已跳过: %s", path)
            return None
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        logger.warning("读取技能失败 %s: %s", path, e)
        return None
    parsed = parse_skill_text(text, default_name=name)
    parsed["path"] = str(path)
    parsed["chars"] = len(parsed["body"])
    parsed["references"] = _list_skill_references(directory, path)
    return parsed


def list_skills(include_body: bool = False) -> List[Dict[str, Any]]:
    """列出可用技能（默认只返回元数据，不含完整正文，体现渐进披露）

    Args:
        include_body: 是否在结果中附带 body（一般只在调试/导出时用）
    """
    if not SKILLS_DIR.exists() or not SKILLS_DIR.is_dir():
        return []
    result: List[Dict[str, Any]] = []
    try:
        entries = sorted(SKILLS_DIR.iterdir(), key=lambda p: p.name)
    except OSError:
        return []
    for entry in entries:
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        skill = _read_skill_dir(entry)
        if skill is not None:
            if not include_body:
                skill = {k: v for k, v in skill.items() if k != "body"}
            result.append(skill)
    return result


def get_skill(name: str) -> Optional[Dict[str, Any]]:
    """读取指定技能的完整内容（名称按目录名匹配）"""
    key = str(name or "").strip()
    if not valid_skill_name(key):
        return None
    if not SKILLS_DIR.exists():
        return None
    directory = SKILLS_DIR / key
    if not directory.is_dir():
        return None
    return _read_skill_dir(directory)


def format_skill(skill: Dict[str, Any]) -> str:
    """把技能格式化为可读/可回填模型的文本（含附带引用文件清单）"""
    lines = [
        f"# 技能: {skill.get('name', '')}",
        f"描述: {skill.get('description') or '（无描述）'}",
    ]
    tags = skill.get("tags") or []
    if tags:
        lines.append(f"标签: {', '.join(str(t) for t in tags)}")
    if skill.get("path"):
        lines.append(f"路径: {skill['path']}")
    refs = skill.get("references") or []
    if refs:
        lines.append('附带引用文件（用 load_skill(name, reference="...") 按需读取）:')
        for ref in refs[:30]:
            lines.append(f"  - {ref}")
        if len(refs) > 30:
            lines.append(f"  ... 其余 {len(refs) - 30} 个省略")
    lines.append("-" * 40)
    lines.append(str(skill.get("body") or "").strip())
    return "\n".join(lines).strip()


def get_skill_index_text() -> str:
    """生成注入系统提示词的技能索引（仅名称+描述，限制总字符；无技能/禁用时返回空串）"""
    if not skills_enabled():
        return ""
    skills = list_skills()
    if not skills:
        return ""
    max_chars = max(80, _config_int("skill_index_max_chars", 1500))
    lines = [
        "## 可用技能（按需加载）",
        "以下技能是用户提供的可复用流程指引。需要时先调用 load_skill(name) 读取完整流程，不要凭空猜测技能内容或跳过步骤：",
    ]
    for s in skills:
        desc = str(s.get("description") or "").strip() or "（无描述）"
        lines.append(f"- `{s['name']}`: {desc}")
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 20].rstrip() + "\n...（更多技能已省略）"
    return text
