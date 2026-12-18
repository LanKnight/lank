"""
skill_cli.py - `lank skill list|show` 命令（纯标准库）

用法：
  lank skill list [--json]          列出 ~/.lank/skills 下的技能索引
  lank skill show <name> [--json]   查看某个技能的完整内容

SKILL.md 格式：
  ---
  name: paper-analysis
  description: 论文精读与复现分析流程，需要分析学术论文时使用
  tags: research, paper
  ---
  # 正文（步骤清单、输出模板等）
"""

import json
from typing import List

USAGE = """用法:
  lank skill list [--json]                          列出可用技能（名称/描述/标签）
  lank skill show <name> [--reference <path>] [--json]
                                                   查看技能完整内容或附带引用文件

技能目录: ~/.lank/skills/<技能名>/SKILL.md（简单 frontmatter：name/description/tags）；
可选附带引用文件（如 references/checklist.md）在技能正文列出的清单中按需读取。
渐进加载: 系统提示词只注入技能索引；模型需要时调用 load_skill(name[, reference]) 读取正文/引用。
"""


def run_skill_command(args: List[str]) -> int:
    from . import skills

    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    sub = args[0]
    rest = args[1:]

    if sub == "list":
        as_json = "--json" in rest
        items = skills.list_skills()
        if as_json:
            payload = [
                {"name": s.get("name", ""), "description": s.get("description", ""),
                 "tags": s.get("tags", []), "chars": s.get("chars", 0),
                 "path": s.get("path", ""),
                 "references": s.get("references", [])}
                for s in items
            ]
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if not items:
            print(f"没有可用技能（技能目录: {skills.SKILLS_DIR}）")
            return 0
        print(f"可用技能（{len(items)} 个，目录: {skills.SKILLS_DIR}）:")
        for s in items:
            tags = f" [{', '.join(str(t) for t in s.get('tags') or [])}]" if s.get("tags") else ""
            print(f"- {s.get('name', '')}: {s.get('description') or '（无描述）'}{tags}")
        return 0

    if sub == "show":
        as_json = "--json" in rest
        ref_path = ""
        names = []
        i = 0
        while i < len(rest):
            a = rest[i]
            if a == "--json":
                i += 1
                continue
            if a == "--reference" and i + 1 < len(rest):
                ref_path = rest[i + 1]
                i += 2
                continue
            if a.startswith("--reference="):
                ref_path = a.split("=", 1)[1]
                i += 1
                continue
            if not a.startswith("-"):
                names.append(a)
            i += 1
        if not names:
            print("错误: 请提供技能名称\n" + USAGE)
            return 2
        name = names[0]
        skill = skills.get_skill(name)
        if skill is None:
            print(f"错误: 未找到技能: {name}（目录: {skills.SKILLS_DIR}）")
            return 1
        if ref_path:
            ref = skills.get_skill_reference(name, ref_path)
            if ref is None:
                available = skill.get("references") or []
                extra = f"（可用: {', '.join(available[:10])}）" if available else ""
                print(f"错误: 未找到技能引用文件: {name}/{ref_path}{extra}")
                return 1
            if as_json:
                print(json.dumps(ref, ensure_ascii=False, indent=2))
            else:
                print(skills.format_skill_reference(ref))
            return 0
        if as_json:
            print(json.dumps({
                "name": skill.get("name", ""),
                "description": skill.get("description", ""),
                "tags": skill.get("tags", []),
                "path": skill.get("path", ""),
                "references": skill.get("references", []),
                "body": skill.get("body", ""),
            }, ensure_ascii=False, indent=2))
            return 0
        print(skills.format_skill(skill))
        return 0

    print(f"未知 skill 子命令: {sub}\n{USAGE}")
    return 2
