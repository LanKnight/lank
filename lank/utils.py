"""
工具函数模块 - 主题、统计、导出等创意功能
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_config

STATS_FILE = Path.home() / ".lank" / "stats.json"


def atomic_write_json(path: Path, data: Any) -> bool:
    """原子写入 JSON 文件（临时文件 + os.replace，防止写坏）

    tmp 文件名带随机后缀，避免多线程并发写同一目标时互相截断。
    """
    import uuid
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        return False


# ===== 主题系统 =====

THEMES = {
    "default": {
        "name": "默认",
        "primary": "bright_cyan",
        "secondary": "magenta",
        "accent": "yellow",
        "success": "green",
        "error": "red",
        "panel_border": "bright_cyan",
        "user_color": "cyan",
        "ai_color": "magenta",
        "system_color": "green",
    },
    "dark": {
        "name": "暗色",
        "primary": "blue",
        "secondary": "purple",
        "accent": "gold",
        "success": "green",
        "error": "red",
        "panel_border": "blue",
        "user_color": "light_cyan",
        "ai_color": "light_magenta",
        "system_color": "light_green",
    },
    "cyberpunk": {
        "name": "赛博朋克",
        "primary": "bright_magenta",
        "secondary": "bright_cyan",
        "accent": "bright_yellow",
        "success": "bright_green",
        "error": "bright_red",
        "panel_border": "bright_magenta",
        "user_color": "bright_cyan",
        "ai_color": "bright_magenta",
        "system_color": "bright_green",
    },
    "hacker": {
        "name": "黑客",
        "primary": "green",
        "secondary": "bright_green",
        "accent": "yellow",
        "success": "green",
        "error": "red",
        "panel_border": "green",
        "user_color": "bright_green",
        "ai_color": "green",
        "system_color": "dark_green",
    },
    "sunset": {
        "name": "日落",
        "primary": "orange1",
        "secondary": "hot_pink",
        "accent": "gold1",
        "success": "green",
        "error": "red",
        "panel_border": "orange1",
        "user_color": "orange1",
        "ai_color": "hot_pink",
        "system_color": "light_sky_blue",
    },
}


def get_theme() -> Dict[str, str]:
    """获取当前主题配置"""
    theme_name = get_config("theme", "default")
    return THEMES.get(theme_name, THEMES["default"])


def smart_truncate(text: str, limit: int, keep_ratio: float = 0.6) -> str:
    """首尾截断（成熟 Agent 的标配做法）

    命令/工具输出超预算时，错误信息、退出码、结论往往在**结尾**；纯截头会丢掉
    关键信号。改为保留开头 + 结尾、丢弃中间，同等 token 预算下信息密度更高。
    返回值长度不超过 limit。
    """
    if not isinstance(text, str):
        return text
    if limit <= 0 or len(text) <= limit:
        return text
    note = f"\n... [已截断：共 {len(text)} 字符，保留首尾]\n"
    budget = limit - len(note)
    if budget <= 0:
        return text[:limit]
    head = int(budget * keep_ratio)
    tail = budget - head
    if tail <= 0:
        return text[:head] + note
    return text[:head] + note + text[-tail:]


def trim_history(history: List[Dict[str, Any]], limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """会话滑动窗口：防止长会话上下文无限增长（优化清单 #上下文）"""
    if limit is None:
        limit = int(get_config("max_history", 100))
    if len(history) > limit:
        return history[-limit:]
    return history


def list_themes() -> str:
    """列出所有可用主题"""
    lines = ["🎨 可用主题:", ""]
    current = get_config("theme", "default")
    for key, theme in THEMES.items():
        marker = " ✅" if key == current else ""
        lines.append(f"  {key:15s} - {theme['name']}{marker}")
    return "\n".join(lines)


# ===== 使用统计 =====

def _load_stats() -> Dict[str, Any]:
    """加载统计数据"""
    if STATS_FILE.exists():
        try:
            with open(STATS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {
        "first_use": datetime.now().isoformat(),
        "total_sessions": 0,
        "total_messages": 0,
        "total_tool_calls": 0,
        "total_prompt_tokens": 0,
        "total_completion_tokens": 0,
        "total_tokens": 0,
        "daily_stats": {},
    }


def _save_stats(stats: Dict[str, Any]) -> None:
    """保存统计数据（原子写）"""
    atomic_write_json(STATS_FILE, stats)


def record_session(messages_count: int, tool_calls: int = 0) -> None:
    """记录一次会话"""
    stats = _load_stats()
    stats["total_sessions"] = stats.get("total_sessions", 0) + 1
    stats["total_messages"] = stats.get("total_messages", 0) + messages_count
    stats["total_tool_calls"] = stats.get("total_tool_calls", 0) + tool_calls
    
    today = datetime.now().strftime("%Y-%m-%d")
    if today not in stats.get("daily_stats", {}):
        stats.setdefault("daily_stats", {})[today] = {
            "sessions": 0,
            "messages": 0,
            "tool_calls": 0,
        }
    stats["daily_stats"][today]["sessions"] += 1
    stats["daily_stats"][today]["messages"] += messages_count
    stats["daily_stats"][today]["tool_calls"] += tool_calls
    
    _save_stats(stats)


def record_token_usage(prompt_tokens: int, completion_tokens: int,
                        total_tokens: Optional[int] = None,
                        cached_tokens: int = 0) -> None:
    """累加并落盘 token 用量（来自 API 响应的 usage；cached_tokens 为 prompt cache 命中）"""
    prompt_tokens = int(prompt_tokens or 0)
    completion_tokens = int(completion_tokens or 0)
    if total_tokens is None:
        total_tokens = prompt_tokens + completion_tokens
    total_tokens = int(total_tokens or 0)
    cached_tokens = max(0, int(cached_tokens or 0))
    if total_tokens <= 0:
        return
    stats = _load_stats()
    stats["total_prompt_tokens"] = stats.get("total_prompt_tokens", 0) + prompt_tokens
    stats["total_completion_tokens"] = stats.get("total_completion_tokens", 0) + completion_tokens
    stats["total_tokens"] = stats.get("total_tokens", 0) + total_tokens
    if cached_tokens:
        stats["total_cached_tokens"] = stats.get("total_cached_tokens", 0) + cached_tokens
    today = datetime.now().strftime("%Y-%m-%d")
    day = stats.setdefault("daily_stats", {}).setdefault(
        today, {"sessions": 0, "messages": 0, "tool_calls": 0}
    )
    day["tokens"] = day.get("tokens", 0) + total_tokens
    if cached_tokens:
        day["cached_tokens"] = day.get("cached_tokens", 0) + cached_tokens
    _save_stats(stats)


def get_today_tokens() -> int:
    """今日已用 token 总量（读取 stats.json 的 daily_stats，供每日配额检查）"""
    try:
        stats = _load_stats()
        today = datetime.now().strftime("%Y-%m-%d")
        day = (stats.get("daily_stats") or {}).get(today) or {}
        return int(day.get("tokens", 0) or 0)
    except Exception:
        return 0


def get_stats_summary() -> str:
    """获取统计摘要"""
    stats = _load_stats()
    
    first_use = stats.get("first_use", "")[:10]
    total_sessions = stats.get("total_sessions", 0)
    total_messages = stats.get("total_messages", 0)
    total_tool_calls = stats.get("total_tool_calls", 0)
    
    lines = [
        "📊 使用统计",
        "=" * 40,
        f"首次使用: {first_use}",
        f"总会话数: {total_sessions}",
        f"总消息数: {total_messages}",
        f"工具调用: {total_tool_calls}",
    ]

    total_tokens = stats.get("total_tokens", 0)
    if total_tokens:
        lines.append(
            f"Token 用量: 输入 {stats.get('total_prompt_tokens', 0):,} / "
            f"输出 {stats.get('total_completion_tokens', 0):,} / 合计 {total_tokens:,}"
        )
    cached_total = stats.get("total_cached_tokens", 0)
    if cached_total:
        prompt_total = stats.get("total_prompt_tokens", 0)
        rate = cached_total / prompt_total * 100 if prompt_total else 0.0
        lines.append(f"缓存命中: {cached_total:,} tokens（占输入 {rate:.1f}%）")
    lines.append("")
    
    # 最近 7 天统计
    daily = stats.get("daily_stats", {})
    recent_days = sorted(daily.keys(), reverse=True)[:7]
    if recent_days:
        lines.append("最近 7 天:")
        for day in recent_days:
            d = daily[day]
            lines.append(f"  {day}: {d['sessions']} 会话, {d['messages']} 消息, {d['tool_calls']} 工具调用")
    
    return "\n".join(lines)


# ===== 导出功能 =====

def export_conversation(messages: List[Dict[str, Any]], format: str = "markdown") -> Optional[str]:
    """导出对话
    
    Args:
        messages: 对话消息列表
        format: 导出格式 (markdown/json)
    
    Returns:
        导出文件路径，失败返回 None
    """
    if not messages:
        return None
    
    export_dir = Path.home() / ".lank" / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if format == "json":
        filepath = export_dir / f"conversation_{timestamp}.json"
        data = {
            "exported_at": datetime.now().isoformat(),
            "messages": messages,
        }
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return str(filepath)
        except Exception:
            return None
    
    else:  # markdown
        filepath = export_dir / f"conversation_{timestamp}.md"
        lines = [
            "# LANK 对话导出",
            f"导出时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"消息数: {len(messages)}",
            "",
            "---",
            "",
        ]
        
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            
            if role == "user":
                lines.append(f"### 👤 用户\n\n{content}\n")
            elif role == "assistant":
                lines.append(f"### 🤖 AI\n\n{content}\n")
            elif role == "system":
                lines.append(f"> ⚙️ {content}\n")
            elif role == "tool":
                lines.append(f"> 🔧 工具结果: {content[:200]}\n")
        
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            return str(filepath)
        except Exception:
            return None


# ===== 版本检查 =====


def _ver_key(v: str) -> List[int]:
    """将版本号解析为整数列表：去掉前缀 v、每段取前导数字、非数字段记 0"""
    parts: List[int] = []
    for seg in str(v or "").strip().lstrip("vV").split("."):
        num = ""
        for ch in seg:
            if ch.isdigit():
                num += ch
            else:
                break
        parts.append(int(num) if num else 0)
    return parts or [0]


def is_newer_version(latest: str, current: str) -> bool:
    """语义化版本比较（修复旧版字符串比较 bug："1.10" 不再被误判为小于 "1.9"）。纯函数、可离线单测。"""
    a, b = _ver_key(latest), _ver_key(current)
    n = max(len(a), len(b))
    a = a + [0] * (n - len(a))
    b = b + [0] * (n - len(b))
    return a > b


def check_for_updates() -> str:
    """检查更新（简单实现）"""
    try:
        import urllib.request
        import json as json_module
        
        url = "https://api.github.com/repos/LanKnight/lank/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "lank"})
        
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json_module.loads(response.read().decode())
            latest_version = data.get("tag_name", "").lstrip("v")
            
            from . import __version__
            current_version = __version__
            
            if latest_version and is_newer_version(latest_version, current_version):
                return f"📢 发现新版本: v{latest_version} (当前: v{current_version})\n   请执行: pip install --upgrade lank"
            else:
                return f"✅ 当前已是最新版本: v{current_version}"
    except Exception:
        return "⚠️ 无法检查更新（请检查网络连接）"
