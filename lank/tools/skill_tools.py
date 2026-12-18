"""
tools/skill_tools.py - Skill 工具（渐进式披露：先索引，再按需 load_skill）

load_skill(name)：读取 ~/.lank/skills/<name>/SKILL.md 完整流程（受 skill_max_chars 限制）
list_skills()：列出可用技能索引
两者为只读本地指引（untrusted_output=False）；技能不存在/禁用时抛结构化 ToolError。
"""

from ..config import get_config
from ..skills import (
    format_skill,
    format_skill_reference,
    get_skill,
    get_skill_reference,
    list_skills as _list_skills,
    skills_enabled,
)
from . import register_tool
from .errors import ToolError


def _config_int(key: str, default: int) -> int:
    try:
        return int(get_config(key, default))
    except (TypeError, ValueError):
        return default


def _emit_trace(event_type: str, data: dict) -> None:
    try:
        from ..agent.trace import emit_event
        emit_event(event_type, data)
    except Exception:
        pass


def list_skills() -> str:
    """列出可用技能（名称 + 一句话描述）"""
    if not skills_enabled():
        raise ToolError("技能系统已关闭（skills_enabled=false）",
                        code="skill_disabled", hint="设置 skills_enabled=true 后重试")
    skills = _list_skills()
    if not skills:
        return "当前没有可用技能（在 ~/.lank/skills/<技能名>/SKILL.md 创建）"
    lines = [f"可用技能（{len(skills)} 个；用 load_skill(name) 读取完整流程）:"]
    for s in skills:
        tags = f" [{', '.join(str(t) for t in s.get('tags') or [])}]" if s.get("tags") else ""
        lines.append(f"- {s['name']}: {s.get('description') or '（无描述）'}{tags}")
    return "\n".join(lines)


def load_skill(name: str, reference: str = "") -> str:
    """读取指定技能的完整流程，或按 reference 读取其附带引用文件（渐进式披露第二/三级）"""
    if not skills_enabled():
        raise ToolError("技能系统已关闭（skills_enabled=false）",
                        code="skill_disabled", hint="设置 skills_enabled=true 后重试")
    key = str(name or "").strip()
    ref = str(reference or "").strip()
    max_chars = max(200, _config_int("skill_max_chars", 6000))
    if ref:
        got = get_skill_reference(key, ref)
        if got is None:
            if get_skill(key) is None:
                raise ToolError(
                    f"未找到技能: {key or '(空)'}",
                    code="skill_not_found",
                    hint="通过技能索引或 list_skills 查看可用技能名（检查 ~/.lank/skills/<名称>/SKILL.md）",
                )
            available = (get_skill(key) or {}).get("references") or []
            hint = ("可用引用文件: " + ", ".join(available[:10])) if available else "该技能没有附带引用文件"
            raise ToolError(
                f"未找到技能引用文件: {key}/{ref}",
                code="skill_reference_not_found",
                hint=hint,
            )
        text = format_skill_reference(got)
        truncated = len(text) > max_chars
        if truncated:
            text = text[: max_chars - 20].rstrip() + "\n...（技能引用内容过长已截断）"
        _emit_trace("skill_load", {
            "name": key,
            "reference": got.get("reference", ref),
            "chars": len(text),
            "truncated": truncated,
        })
        return text

    skill = get_skill(key)
    if skill is None:
        raise ToolError(
            f"未找到技能: {key or '(空)'}",
            code="skill_not_found",
            hint="通过技能索引或 list_skills 查看可用技能名（检查 ~/.lank/skills/<名称>/SKILL.md）",
        )
    text = format_skill(skill)
    truncated = len(text) > max_chars
    if truncated:
        text = text[: max_chars - 20].rstrip() + "\n...（技能内容过长已截断）"
    _emit_trace("skill_load", {
        "name": skill.get("name", ""),
        "reference": "",
        "chars": len(text),
        "truncated": truncated,
    })
    return text


register_tool(
    name="load_skill",
    description=(
        "读取指定技能的完整流程指引（系统提示词中只有技能索引）；"
        "传入 reference 时可进一步读取该技能的附带引用文件（如 references/checklist.md）"
    ),
    func=load_skill,
    parameters=[
        {"name": "name", "type": "string", "description": "技能名称（见技能索引或 list_skills）"},
        {"name": "reference", "type": "string", "description": "附带引用文件相对路径（可选；见技能正文列出的引用清单）", "required": False},
    ],
    category="skill",
    danger_level=0,
    approval="none",
    untrusted_output=False,
    readonly=True,
)

register_tool(
    name="list_skills",
    description="列出本地可用的技能（名称与一句话描述，便于按需 load_skill）",
    func=list_skills,
    parameters=[],
    category="skill",
    danger_level=0,
    approval="none",
    untrusted_output=False,
    readonly=True,
)
