"""
配置管理模块 - 管理 ~/.lank/config.json
支持 lank set 交互式配置
"""

import json
import os
import sys
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from .logs import get_logger
from .model_config import (
    DEFAULT_API_BASE,
    DEFAULT_MODEL,
    DEFAULT_MODEL_PARAMS,
    DEFAULT_SYSTEM_PROMPT,
)

logger = get_logger("config")

# 写路径锁：防止并发 set_config 读-改-写丢更新
_config_lock = threading.Lock()

CONFIG_DIR = Path.home() / ".lank"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "completed": False,
    "api_key": "",
    "api_base": DEFAULT_API_BASE,
    "model": DEFAULT_MODEL,
    "user_name": "用户",
    "ai_name": "LANK",
    "temperature": DEFAULT_MODEL_PARAMS["temperature"],
    "max_tokens": DEFAULT_MODEL_PARAMS["max_tokens"],
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "theme": "default",
    "working_dir": "",  # 空字符串表示使用当前工作目录（os.getcwd()）
    "safe_mode": True,  # 危险操作前是否需要确认
    "memory_enabled": True,
    "max_history": 100,
    # ── v0.3.0：ReAct 框架 ──
    "auto_mode": False,             # True 时计划自动确认、review 自动通过（全自动）
    "test_mode": False,             # 测试/演示模式：工具免确认（危险命令黑名单仍拦截）、计划终审自动通过
    "max_plan_steps": 8,            # 单计划最大步骤数（步骤越多每步固定开销越大，控制成本）
    "max_review_rounds": 2,         # review 未达标最大迭代轮数
    "max_tool_rounds": 25,          # 单次请求中最多连续工具调用轮数（控制成本，防无限循环）
    "plan_prompt": "",              # 覆盖 PLAN_PROMPT
    "exec_prompt": "",              # 覆盖 EXEC_PROMPT
    "review_prompt": "",            # 覆盖 REVIEW_PROMPT
    # ── 安全与上下文 ──
    "tool_output_limit": 4096,      # 工具结果截断字符数（喂回模型的文本是 token 大头，取精简值）
    "tool_max_retries": 1,          # 可重试且只读/幂等工具失败后的自动重试次数（0=不重试）
    "cmd_output_limit": 6144,       # 命令输出截断字符数
    "cmd_timeout": 60,              # 命令超时秒数
    "cmd_allowlist": [],            # 命令白名单（可自动执行）
    "api_max_retries": 2,           # API 429/5xx 退避重试次数
    "api_rate_limit_rpm": 0,        # 本地 API 速率限制：每分钟最大请求次数（0=不限）
    "api_daily_token_quota": 0,     # 每日 token 用量配额（0=不限；按 stats.json 当日 tokens 检查）
    "circuit_breaker_threshold": 5, # 同一模型连续失败多少次后熔断（<=0 关闭熔断）
    "circuit_breaker_cooldown": 60, # 熔断冷却秒数（冷却后 half-open 允许探测一次）
    "tool_idempotency_enabled": True,  # 幂等写工具结果缓存（重复调用直接返回缓存，不重复副作用）
    "tool_idempotency_ttl": 300,       # 幂等结果缓存有效期（秒；0=不缓存）
    "tool_idempotency_cache_max": 256, # 幂等结果缓存最大条目数
    "workspace_sandbox": True,      # 文件工具工作区沙箱：拒绝访问工作区外路径（绝对路径/../符号链接逃逸）
    "workspace_allow_outside": [],  # 沙箱例外：额外允许访问的目录（绝对路径或 ~ 路径列表）
    "untrusted_output_markers": True,  # 工具结果包裹不可信标记（防间接提示词注入，配合系统提示词声明）
    # ── MCP（Model Context Protocol）客户端 ──
    "mcp_enabled": True,             # 是否加载 mcp_servers 中的外部 MCP 工具
    "mcp_servers": {},               # {name: {command, args, cwd?, env?, enabled?}}；示例见 README / lank mcp --help
    "mcp_connect_timeout": 20,       # MCP 握手与 tools/list 超时（秒）
    "mcp_call_timeout": 60,          # MCP tools/call 单次超时（秒）
    # ── 模型层 API 工程（P2）──
    "fallback_models": [],           # 主模型重试耗尽后的备用模型列表（按序降级，成功后本实例粘性切换）
    "structured_output_mode": "json_schema",  # 结构化输出起点：json_schema / json_object / none（400 自动降级）
    "structured_output_strict": True,          # json_schema 模式是否传 strict=True
    # ── 最小本地 RAG 知识库（P2）──
    "kb_top_k": 5,                   # kb_search 默认返回片段数
    "kb_chunk_size": 800,            # 切块最大字符数
    "kb_chunk_overlap": 120,         # 相邻块重叠字符数
    "kb_max_file_bytes": 2097152,    # 单文件大小上限（2MB，防大文件灌库）
    "kb_vector_enabled": False,      # 是否叠加本地向量检索增强（复用 memory/vector.py，需 fastembed）
    # ── Subagent 与 Skill 式流程（P2）──
    "subagent_enabled": True,                # 是否允许 subagent 工具创建独立上下文子智能体
    "subagent_max_depth": 1,                 # 子智能体嵌套深度上限（1=禁止递归委派）
    "subagent_result_max_chars": 2000,       # 子智能体回传父级的摘要字符上限
    "subagent_prompt": "",                   # 覆盖 SUBAGENT_PROMPT
    "skills_enabled": True,                  # 是否加载 ~/.lank/skills 下的 SKILL.md 技能
    "skill_index_max_chars": 1500,           # 注入系统提示词的技能索引字符上限
    "skill_max_chars": 6000,                 # load_skill 读取完整流程的字符上限
    # ── 记忆系统 ──
    "memory_summary_max_chars": 2000,         # 会话摘要长度上限
    "memory_long_session_threshold": 20000,   # 触发长会话增量总结的 token 阈值
    "memory_top_k": 5,                        # 检索注入条数
    "memory_relevance_weight": 0.4,           # 检索权重：相关性
    "memory_freshness_weight": 0.3,           # 检索权重：新鲜度
    "memory_importance_weight": 0.3,          # 检索权重：重要性
    "memory_max_facts": 200,                  # 语义记忆容量上限
    "memory_auto_extract": True,              # 会话后自动抽取画像
    "memory_profile_top_k": 12,               # 注入系统提示词的用户画像事实条数上限（按相关性×重要性排序）
    "memory_max_inject_chars": 2500,          # 注入系统提示词的记忆文本总长上限（防长期记忆变成 token 炸弹）
    "memory_dedup_similarity": 0.85,          # 事实近似去重的相似度阈值（0~1，低于则不合并）
    "memory_procedural_enabled": True,        # 任务成功后沉淀“可复用流程”（程序性记忆）
    "memory_procedure_top_k": 3,              # 规划阶段注入的可复用流程条数上限
    "memory_vector_enabled": False,           # 可选：本地向量嵌入增强检索（需 fastembed，未装自动降级）
    "memory_vector_model": "Xenova/all-MiniLM-L6-v2",  # 本地嵌入模型名（多语言可换 bge 系列）
    "max_step_context_chars": 120000,         # 单步工具循环消息累计字符预算护栏（防单步上下文失控）
    "planner_history_chars": 8000,            # 规划阶段携带的历史对话字符预算（多轮对话防历史膨胀）
    "trace_enabled": True,                    # 任务轨迹 trace 落盘（~/.lank/runs/<run_id>.jsonl，供回放/网页）
    "run_max_tokens": 200000,                 # 单任务 token 预算上限（0=不限制；超限写 run_aborted 并保留已完成步骤）
    "run_timeout_seconds": 1800,              # 单任务墙钟超时秒数（0=不限制）
}



def ensure_config_dir() -> None:
    """确保配置目录存在"""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


# 进程级配置缓存：避免高频 get_config 反复读盘（优化清单 #6）
_config_cache: Optional[Dict[str, Any]] = None
_config_mtime: Optional[float] = None   # 缓存对应的文件 mtime（外部修改检测）
# 被环境变量覆盖的键（保存配置时剥离，保持 env > 文件的优先级语义）
_env_overrides: set = set()


def _invalidate_cache() -> None:
    """使配置缓存失效"""
    global _config_cache, _config_mtime
    _config_cache = None
    _config_mtime = None


def _current_mtime() -> Optional[float]:
    try:
        return CONFIG_FILE.stat().st_mtime if CONFIG_FILE.exists() else None
    except OSError:
        return None


def load_config() -> Dict[str, Any]:
    """加载配置，如果文件不存在则返回默认配置

    优先级（从高到低）：
    1. 环境变量 OPENAI_API_KEY（如果设置了，会覆盖配置文件中的值）
    2. 配置文件 ~/.lank/config.json
    3. 默认配置

    带进程级缓存，set_config/save_config 后自动失效。
    """
    global _config_cache, _config_mtime
    cached = _config_cache  # 原子读引用，避免判空与复制之间被置 None 的竞态
    if cached is not None:
        # 外部修改检测：文件 mtime 变化则强制重载
        if _current_mtime() == _config_mtime:
            return dict(cached)
        _config_cache = None  # 外部改过，重载

    ensure_config_dir()
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            # 合并默认配置，确保新字段存在
            merged = DEFAULT_CONFIG.copy()
            merged.update(cfg)
        except (json.JSONDecodeError, IOError):
            merged = DEFAULT_CONFIG.copy()
    else:
        merged = DEFAULT_CONFIG.copy()

    # 环境变量覆盖：OPENAI_API_KEY
    env_key = os.environ.get("OPENAI_API_KEY", "").strip()
    env_overrides: set = set()
    if env_key:
        merged["api_key"] = env_key
        env_overrides.add("api_key")

    # 环境变量覆盖：OPENAI_API_BASE
    env_base = os.environ.get("OPENAI_API_BASE", "").strip()
    if env_base:
        merged["api_base"] = env_base
        env_overrides.add("api_base")

    # 环境变量覆盖：OPENAI_MODEL
    env_model = os.environ.get("OPENAI_MODEL", "").strip()
    if env_model:
        merged["model"] = env_model
        env_overrides.add("model")

    global _env_overrides
    _env_overrides = env_overrides
    _config_mtime = _current_mtime()
    _config_cache = merged
    return dict(merged)


def save_config(config: Dict[str, Any]) -> bool:
    """保存配置到文件（原子写，成功后失效缓存；tmp 名唯一防并发写冲突）

    落盘前剥离被环境变量覆盖的键——env 优先级高于文件，
    不该把 env 注入值固化进 config.json。
    """
    ensure_config_dir()
    to_write = {k: v for k, v in config.items() if k not in _env_overrides}
    tmp = CONFIG_FILE.with_name(f"{CONFIG_FILE.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(to_write, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)
        _invalidate_cache()
        return True
    except IOError as e:
        logger.error("保存配置失败: %s", e)
        return False


def get_config(key: str, default: Any = None) -> Any:
    """获取单个配置项"""
    config = load_config()
    return config.get(key, default)


def get_int(key: str, default: int) -> int:
    """安全读取整数配置（非法值回退默认，不崩溃）"""
    try:
        return int(load_config().get(key, default))
    except (TypeError, ValueError):
        return default


def set_config(key: str, value: Any) -> bool:
    """设置单个配置项（加锁防并发丢更新；env 覆盖的键不会被写入文件）"""
    with _config_lock:
        if key in _env_overrides:
            logger.warning("配置项 %s 由环境变量管理，无法写入文件", key)
            return False
        config = load_config()
        config[key] = value
        return save_config(config)


# 进程内工作目录覆盖（评测/网页多任务隔离用：不修改用户配置文件）
_working_dir_override: Optional[str] = None


@contextmanager
def working_dir_override(path: str):
    """临时覆盖 get_working_dir() 的返回值（退出上下文自动恢复）

    评测（lank eval）需要在独立工作区跑任务，又不污染 ~/.lank/config.json 的 working_dir；
    所有工具/执行器都通过 get_working_dir() 取目录，因此这里用进程内覆盖即可全局生效。
    """
    global _working_dir_override
    prev = _working_dir_override
    _working_dir_override = str(path)
    try:
        yield _working_dir_override
    finally:
        _working_dir_override = prev


def get_working_dir() -> str:
    """获取当前工作目录

    优先级：进程内临时覆盖（working_dir_override，评测用）> 配置 working_dir（若存在）
    > os.getcwd()
    """
    if _working_dir_override:
        return _working_dir_override
    config = load_config()
    configured_dir = config.get("working_dir", "")
    if configured_dir and os.path.isdir(configured_dir):
        return configured_dir
    return os.getcwd()



def _mask_sensitive_value(value: str) -> str:
    """脱敏敏感值（API Key 等）"""
    if not value:
        return "⚠️ 未设置"
    if value.startswith("sk-") or value.startswith("org-"):
        if len(value) > 12:
            return value[:6] + "*" * (len(value) - 10) + value[-4:]
        return "****"
    return value


def _looks_like_api_key(value: str) -> bool:
    """判断值是否看起来像 API Key 而非 URL"""
    if not value:
        return False
    return (value.startswith("sk-") or value.startswith("org-")) and not value.startswith("http")


def validate_config(config: Dict[str, Any]) -> List[str]:
    """验证配置，返回警告列表"""
    warnings = []

    # 检查 api_key 未设置
    if not config.get("api_key"):
        warnings.append("⚠️ 未设置 api_key，AI 功能不可用。请执行: lank set")

    # 检查 api_base 是否像 API Key（填反了）
    api_base = config.get("api_base", "")
    if _looks_like_api_key(api_base):
        warnings.append(
            f"⚠️ api_base 的值看起来像 API Key（以 sk- 开头），"
            f"你可能把 api_key 填到了 api_base 字段。"
            f"\n  💡 请执行: lank set set api_base {DEFAULT_API_BASE}"
        )

    # 检查 api_base 是否包含 /v1 后缀（OpenAI SDK 会自动加）
    if api_base.endswith("/v1") or api_base.endswith("/v1/"):
        warnings.append(
            "⚠️ api_base 地址末尾的 /v1 是多余的（SDK 会自动追加）。"
        )

    # 检查 temperature 范围
    temp = config.get("temperature", 0.7)
    if isinstance(temp, (int, float)) and not 0 <= temp <= 2:
        warnings.append(f"⚠️ temperature 应在 0-2 范围内，当前为 {temp}")

    return warnings


def print_config(config: Dict[str, Any]) -> None:
    """以可读格式打印配置"""
    print("\n" + "=" * 50)
    print("  📋 LANK 当前配置")
    print("=" * 50)

    # 敏感信息脱敏
    display_config = config.copy()
    if display_config.get("api_key"):
        display_config["api_key"] = _mask_sensitive_value(display_config["api_key"])
    if display_config.get("api_base"):
        display_config["api_base"] = _mask_sensitive_value(display_config["api_base"])

    for key, value in display_config.items():
        if key == "completed":
            continue
        # 格式化输出
        key_str = key.replace("_", " ").title()
        if isinstance(value, bool):
            value_str = "✅ 是" if value else "❌ 否"
        elif isinstance(value, str) and not value:
            value_str = "⚠️ 未设置"
        else:
            value_str = str(value)
        
        # 标记来自环境变量的配置项
        if key == "api_key" and os.environ.get("OPENAI_API_KEY", "").strip():
            value_str += " [环境变量]"
        elif key == "api_base" and os.environ.get("OPENAI_API_BASE", "").strip():
            value_str += " [环境变量]"
        elif key == "model" and os.environ.get("OPENAI_MODEL", "").strip():
            value_str += " [环境变量]"
        
        print(f"  {key_str:20s}: {value_str}")
    print("=" * 50 + "\n")



def run_setup_wizard() -> None:
    """运行交互式配置向导"""
    config = load_config()
    
    print("\n" + "=" * 50)
    print("  🔧 LANK 配置向导")
    print("=" * 50)
    print("  (直接回车保持当前值不变)")
    print()
    
    # API Key
    current = config.get("api_key", "")
    hint = current[:4] + "****" if current else "未设置"
    val = input(f"  DeepSeek API Key [{hint}]: ").strip()
    if val:
        config["api_key"] = val
    
    # API Base
    current = config.get("api_base", DEFAULT_CONFIG["api_base"])
    val = input(f"  API 地址 [{current}]: ").strip()
    if val:
        if _looks_like_api_key(val):
            print("  ⚠️ 这看起来像 API Key 而不是 URL！")
            print(f"     请输入 API 地址（如 {DEFAULT_API_BASE}），API Key 请填在上一步。")
            print("     本次输入已忽略，保持原值。")
        else:
            config["api_base"] = val
    
    # Model
    current = config.get("model", DEFAULT_CONFIG["model"])
    val = input(f"  模型名称 [{current}]: ").strip()
    if val:
        config["model"] = val
    
    # User name
    current = config.get("user_name", DEFAULT_CONFIG["user_name"])
    val = input(f"  你的称呼 [{current}]: ").strip()
    if val:
        config["user_name"] = val
    
    # AI name
    current = config.get("ai_name", DEFAULT_CONFIG["ai_name"])
    val = input(f"  AI 名称 [{current}]: ").strip()
    if val:
        config["ai_name"] = val
    
    # Temperature
    current = config.get("temperature", DEFAULT_CONFIG["temperature"])
    val = input(f"  温度参数 (0-2, 默认 {current}): ").strip()
    if val:
        try:
            config["temperature"] = float(val)
        except ValueError:
            print("  ⚠️ 无效值，使用默认值")
    
    # Safe mode
    current = config.get("safe_mode", DEFAULT_CONFIG["safe_mode"])
    val = input(f"  安全模式 (危险操作前确认) [{'y' if current else 'n'}]: ").strip().lower()
    if val in ("y", "yes", "true"):
        config["safe_mode"] = True
    elif val in ("n", "no", "false"):
        config["safe_mode"] = False
    
    # Working directory
    current = config.get("working_dir", str(Path.cwd()))
    val = input(f"  工作目录 [{current}]: ").strip()
    if val:
        if os.path.isdir(val):
            config["working_dir"] = val
        else:
            print(f"  ⚠️ 目录不存在: {val}，使用当前值")
    
    config["completed"] = True

    if save_config(config):
        print("\n  ✅ 配置保存成功！")
        print_config(config)

        # 配置验证
        warnings = validate_config(config)
        if warnings:
            print("  ── 配置检查 ──")
            for w in warnings:
                print(f"  {w}")
            print()
    else:
        print("\n  ❌ 配置保存失败！")


def run_set_command(args: list) -> int:
    """处理 lank set 命令"""
    if not args:
        # 无参数，运行交互式向导
        run_setup_wizard()
        return 0
    
    subcmd = args[0]
    
    if subcmd == "show":
        config = load_config()
        print_config(config)
        warnings = validate_config(config)
        if warnings:
            print("  ⚠️ 配置检查：")
            for w in warnings:
                print(f"  {w}")
            print()
        return 0
    
    if subcmd == "reset":
        print("  确定要重置所有配置吗？[y/N]")
        ans = input().strip().lower()
        if ans == "y":
            if save_config(DEFAULT_CONFIG.copy()):
                print("  ✅ 配置已重置")
            else:
                print("  ❌ 重置失败")
        return 0
    
    if subcmd == "set" and len(args) >= 3:
        key = args[1]
        value = args[2]
        # 尝试转换类型
        if value.lower() in ("true", "false"):
            value = value.lower() == "true"
        elif value.isdigit():
            value = int(value)
        else:
            try:
                value = float(value)
            except ValueError:
                pass
        if set_config(key, value):
            print(f"  ✅ 已设置 {key} = {value}")
        else:
            print(f"  ❌ 设置失败")
        return 0
    
    if subcmd == "get" and len(args) >= 2:
        value = get_config(args[1])
        print(f"  {args[1]} = {value}")
        return 0

    if subcmd == "verify":
        config = load_config()
        warnings = validate_config(config)
        if warnings:
            print("\n  ⚠️ 发现以下配置问题：\n")
            for w in warnings:
                print(f"  {w}")
            print()
        else:
            print("\n  ✅ 配置检查通过，未发现问题。\n")
        return 0

    # 显示帮助
    print("用法:")
    print("  lank set              - 交互式配置向导")
    print("  lank set show         - 查看当前配置")
    print("  lank set reset        - 重置配置")
    print("  lank set verify       - 验证配置是否正确")
    print("  lank set get <key>    - 获取配置项")
    print("  lank set set <k> <v>  - 设置配置项")
    return 0
