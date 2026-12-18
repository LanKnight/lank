"""
AI 客户端模块 - 调用 DeepSeek API
支持工具调用（function calling）能力 + 流式输出
"""

import json
import re
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import get_config, get_int, set_config, _looks_like_api_key
from .logs import get_logger
from .model_config import (
    DEFAULT_API_BASE,
    DEFAULT_MODEL,
    CLIENT_TIMEOUT,
    CLIENT_MAX_RETRIES,
    MAX_TOOL_CALL_ROUNDS,
    get_model_param,
    build_system_prompt,
)
from .tools import (
    get_all_tools, get_tool, get_tool_descriptions,
    execute_tool_result, needs_confirmation,
)
from .agent.untrusted import get_untrusted_notice, prepare_tool_message
from .resilience import (
    CircuitBreaker,
    CircuitOpenError,
    QuotaExceeded,
    RateLimitExceeded,
    RateLimiter,
)

logger = get_logger("ai_client")


# 尝试导入 openai 库
try:
    from openai import OpenAI
    from openai import (
        APIConnectionError,
        APIError,
        AuthenticationError,
        RateLimitError,
        BadRequestError,
        InternalServerError,
        APITimeoutError,
    )
    HAS_OPENAI = True
    # 只重试可恢复的错误：限流(429)/连接/服务端(5xx)/超时。
    # 其他 4xx（400/401/403/404/422…）是确定性失败，重试无意义。
    _RETRYABLE_ERRORS = (RateLimitError, APIConnectionError, InternalServerError, APITimeoutError)
except ImportError:
    HAS_OPENAI = False
    _RETRYABLE_ERRORS = (Exception,)

    # 未安装 openai 时也提供同名占位异常类：chat/complete 的 except 分支引用它们，
    # 否则异常处理路径会因 NameError 二次崩溃（如触发预算上限时）
    class APIError(Exception):
        pass

    class AuthenticationError(APIError):
        pass

    class RateLimitError(APIError):
        pass

    class APIConnectionError(APIError):
        pass

    class APITimeoutError(APIConnectionError):
        pass

    class BadRequestError(APIError):
        pass

    class InternalServerError(APIError):
        pass


def _build_tool_call_dict(tc: Any) -> Dict[str, Any]:
    """将 OpenAI tool_call 对象转换为 API 消息格式"""
    return {
        "id": tc.id,
        "type": "function",
        "function": {
            "name": tc.function.name,
            "arguments": tc.function.arguments,
        },
    }


def _safe_display_url(url: str) -> str:
    """安全显示 URL/地址，防止 API Key 在错误信息中泄漏"""
    if not url:
        return "(未设置)"
    if url.startswith("sk-") or url.startswith("org-"):
        if len(url) > 12:
            return url[:6] + "****" + url[-4:]
        return "****"
    return url


def _trace_preview(value: Any, limit: int = 300) -> str:
    """trace 里对参数/结果做预览，避免把大段内容写进 JSONL"""
    try:
        if isinstance(value, (dict, list)):
            text = json.dumps(value, ensure_ascii=False, default=str)
        else:
            text = str(value)
    except Exception:
        text = str(value)
    return text if len(text) <= limit else text[:limit] + "…(截断)"


def _trace_emit(event_type: str, data: Dict[str, Any]) -> None:
    """向当前活动 run 的 trace 发事件（无活动 trace 时静默 no-op）"""
    try:
        from .agent.trace import emit_event
        emit_event(event_type, data)
    except Exception:
        pass


def _check_active_budget() -> None:
    """当前任务预算超限时抛 BudgetExceeded（在发出新 API 请求前拦截）"""
    try:
        from .agent.budget import check_budget_or_raise
    except ImportError:
        return
    check_budget_or_raise()


def _budget_error_message(exc: Exception) -> Optional[str]:
    """若异常是 BudgetExceeded，返回面向用户的中止提示；否则 None"""
    try:
        from .agent.budget import BudgetExceeded
        if isinstance(exc, BudgetExceeded):
            return "⚠️ " + str(exc)
    except Exception:
        pass
    return None


def _message_char_len(m: Dict[str, Any]) -> int:
    """单条消息的字符数（content + tool_calls 的函数名与参数）"""
    size = 0
    content = m.get("content")
    if isinstance(content, str):
        size += len(content)
    for tc in m.get("tool_calls", []) or []:
        func = tc.get("function", {}) if isinstance(tc, dict) else {}
        size += len(str(func.get("name", ""))) + len(str(func.get("arguments", "")))
    return size


def _messages_char_len(messages: List[Dict[str, Any]]) -> int:
    """估算消息列表的字符总量（含 content 与 tool_calls 参数）。

    纯函数、零依赖，用于单步上下文预算护栏（防止工具结果在多轮循环中
    无界累积成一枚 token 炸弹）。以字符数近似 token，保守且可离线单测。
    """
    return sum(_message_char_len(m) for m in messages)


def context_breakdown(messages: List[Dict[str, Any]],
                      tools: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """统计一次请求的上下文构成（按角色与工具 schema 的字符数）

    供 trace 的 llm_request 事件与网页「上下文构成」面板使用；
    字符数而非 token：不依赖 tokenizer、零成本、可在离线单测中断言。
    """
    by_role: Dict[str, int] = {}
    for m in messages:
        role = str(m.get("role", "unknown"))
        by_role[role] = by_role.get(role, 0) + _message_char_len(m)
    tool_list = tools or []
    try:
        tools_chars = len(json.dumps(tool_list, ensure_ascii=False)) if tool_list else 0
    except Exception:
        tools_chars = 0
    messages_chars = sum(by_role.values())
    return {
        "system_chars": by_role.get("system", 0),
        "tools_chars": tools_chars,
        "tools_count": len(tool_list),
        "messages_chars": messages_chars,
        "messages_count": len(messages),
        "by_role": by_role,
        "total_chars": messages_chars + tools_chars,
    }


# ── 用量解析（兼容 OpenAI / DeepSeek 的缓存命中字段） ──

def _usage_get(obj: Any, key: str, default: Any = 0) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def extract_usage(usage: Any) -> Dict[str, int]:
    """统一解析响应 usage（对象或 dict），包含 prompt cache 命中 token

    - 通用：prompt_tokens / completion_tokens / total_tokens
    - 缓存命中：OpenAI `prompt_tokens_details.cached_tokens`
      或 DeepSeek `prompt_cache_hit_tokens`（两者取先有值的）
    """
    if usage is None:
        return {}
    prompt = int(_usage_get(usage, "prompt_tokens", 0) or 0)
    completion = int(_usage_get(usage, "completion_tokens", 0) or 0)
    total = int(_usage_get(usage, "total_tokens", 0) or 0) or (prompt + completion)
    cached = 0
    details = _usage_get(usage, "prompt_tokens_details", None)
    if details is not None:
        cached = int(_usage_get(details, "cached_tokens", 0) or 0)
    if not cached:
        hit = _usage_get(usage, "prompt_cache_hit_tokens", None)
        if hit is not None:
            cached = int(hit or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "cached_tokens": max(0, cached),
    }


def _is_bad_request_error(exc: Exception) -> bool:
    """是否为 400 类请求错误（结构化输出降级判断用，兼容未安装 openai 的占位类）"""
    if isinstance(exc, BadRequestError):
        return True
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "status", None)
    return status == 400


def _should_fallback_model(exc: Exception) -> bool:
    """请求失败是否值得尝试备用模型（认证错误除外；模型/上下文相关 400 也尝试）"""
    if isinstance(exc, AuthenticationError):
        return False
    if isinstance(exc, _RETRYABLE_ERRORS):
        return True
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "status", None)
    if isinstance(status, int) and (status == 429 or status >= 500):
        return True
    text = str(exc).lower()
    if isinstance(exc, BadRequestError) and ("model" in text or "context" in text):
        return True
    return False


def _strip_code_fences(text: str) -> str:
    """去掉模型偶尔包裹的 Markdown 代码块围栏"""
    t = (text or "").strip()
    if t.startswith("```"):
        lines = t.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        t = "\n".join(lines).strip()
    return t


def parse_json_content(content: str) -> Tuple[bool, Any, str]:
    """解析模型返回的 JSON 文本（容忍 ```json 代码块）。返回 (ok, data, error)"""
    raw = (content or "").strip()
    if not raw:
        return False, None, "模型返回为空"
    text = _strip_code_fences(raw)
    try:
        return True, json.loads(text), ""
    except json.JSONDecodeError as e:
        return False, None, f"JSON 解析失败: {e}（内容预览: {raw[:200]}）"


def validate_json_schema(data: Any, schema: Any, path: str = "$") -> Optional[str]:
    """轻量 JSON Schema 子集校验（type/required/properties/items/enum）

    返回错误信息或 None。用于结构化输出解析后的最小正确性检查，
    不追求覆盖完整 JSON Schema 规范。
    """
    if not isinstance(schema, dict):
        return None
    typ = schema.get("type")
    if isinstance(typ, list):
        for t in typ:
            sub = dict(schema)
            sub["type"] = t
            if validate_json_schema(data, sub, path) is None:
                return None
        return f"{path}: 类型不匹配（期望 {' / '.join(map(str, typ))}）"

    def _is_type(val: Any, t: str) -> bool:
        if t == "object":
            return isinstance(val, dict)
        if t == "array":
            return isinstance(val, list)
        if t == "string":
            return isinstance(val, str)
        if t == "integer":
            return isinstance(val, int) and not isinstance(val, bool)
        if t == "number":
            return isinstance(val, (int, float)) and not isinstance(val, bool)
        if t == "boolean":
            return isinstance(val, bool)
        if t == "null":
            return val is None
        return True

    if isinstance(typ, str) and not _is_type(data, typ):
        return f"{path}: 期望 {typ}，实际 {type(data).__name__}"
    if "enum" in schema and isinstance(schema.get("enum"), list) and data not in schema["enum"]:
        return f"{path}: 值 {data!r} 不在枚举 {schema['enum']} 中"
    if isinstance(data, dict):
        for required_key in schema.get("required") or []:
            if required_key not in data:
                return f"{path}: 缺少必填字段 {required_key}"
        props = schema.get("properties")
        if isinstance(props, dict):
            for key, value in data.items():
                if key in props:
                    err = validate_json_schema(value, props[key], f"{path}.{key}")
                    if err:
                        return err
    if isinstance(data, list):
        items = schema.get("items")
        if isinstance(items, dict):
            for idx, item in enumerate(data):
                err = validate_json_schema(item, items, f"{path}[{idx}]")
                if err:
                    return err
    return None


# ── 流式响应工具函数 ──

def _accumulate_stream(
    stream_response: Any,
    on_text: Optional[Callable] = None,
) -> Tuple[str, List[Dict[str, Any]], Dict[str, int]]:
    """消费 OpenAI 流式响应，实时回调 on_text，返回 (完整内容, 工具调用列表, usage)

    Args:
        stream_response: OpenAI SDK 返回的流式迭代器
        on_text: 每次收到文本增量时调用 on_text(delta_str)

    Returns:
        (完整文本, tool_calls 列表，格式为 API 消息 dict, usage dict)
        usage: 防御性读取 chunk.usage（部分供应商在末 chunk 携带）；无则为空 dict。
    """
    content_parts: List[str] = []
    usage: Dict[str, int] = {}
    # 按 index 累积 tool call 片段
    tc_buf: Dict[int, Dict[str, Any]] = {}

    for chunk in stream_response:
        # 末尾 chunk 可能携带 usage（未请 stream_options 时通常为空，安全忽略）
        chunk_usage = getattr(chunk, "usage", None)
        if chunk_usage is not None:
            parsed = extract_usage(chunk_usage)
            if parsed:
                usage = parsed
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta is None:
            continue

        # ── 文本增量 ──
        if delta.content:
            content_parts.append(delta.content)
            if on_text:
                on_text(delta.content)

        # ── 工具调用增量（分多个 chunk 到达） ──
        if delta.tool_calls:
            for tc_delta in delta.tool_calls:
                idx = tc_delta.index
                if idx not in tc_buf:
                    tc_buf[idx] = {"id": "", "function_name": "", "arguments": ""}

                entry = tc_buf[idx]
                if tc_delta.id:
                    entry["id"] = tc_delta.id
                if tc_delta.function:
                    if tc_delta.function.name:
                        entry["function_name"] = tc_delta.function.name
                    if tc_delta.function.arguments:
                        entry["arguments"] += tc_delta.function.arguments

    # 组装 tool_calls
    tool_calls: List[Dict[str, Any]] = []
    for idx in sorted(tc_buf.keys()):
        tc = tc_buf[idx]
        if tc["function_name"]:
            tool_calls.append({
                "id": tc["id"],
                "type": "function",
                "function": {
                    "name": tc["function_name"],
                    "arguments": tc["arguments"],
                },
            })

    return "".join(content_parts), tool_calls, usage


# ── AIClient ──

class AIClient:
    """AI 客户端，封装 DeepSeek API 调用和工具调用逻辑"""

    def __init__(self, auto_fix: bool = True):
        self.api_key = get_config("api_key", "")
        self.api_base = get_config("api_base", DEFAULT_API_BASE)
        self.model = get_config("model", DEFAULT_MODEL)

        # ── 配置验证 ──
        self._config_warnings: List[str] = []

        if _looks_like_api_key(self.api_base):
            self._config_warnings.append(
                "⚠️ api_base 的值看起来像是 API Key（以 sk- 开头），"
                "你可能把 api_key 填到了 api_base 字段。"
            )
            if auto_fix:
                if not self.api_key:
                    set_config("api_key", self.api_base)
                    set_config("api_base", DEFAULT_API_BASE)
                    self.api_key = self.api_base
                    self.api_base = DEFAULT_API_BASE
                    self._config_warnings[-1] += "\n  ✅ 已自动修复：将 api_base 的值移到了 api_key。"
                else:
                    self._config_warnings[-1] += (
                        f"\n  💡 请执行: lank set set api_base {DEFAULT_API_BASE}"
                    )

        # 参数优先级：config 显式值 > 模型专属默认 > 全局默认
        # （修正旧 bug：get_model_param 会优先返回模型表值，导致用户 config 被忽略）
        self.temperature = float(get_config(
            "temperature",
            get_model_param(self.model, "temperature", 0.7),
        ))
        self.max_tokens = get_int(
            "max_tokens",
            get_model_param(self.model, "max_tokens", 8192),
        )
        self.ai_name = get_config("ai_name", "LANK")
        self.user_name = get_config("user_name", "用户")
        self.safe_mode = get_config("safe_mode", True)

        # ── token 用量累加（生产级 Agent 标配：让成本可观测）──
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_cached_tokens = 0
        self.total_api_calls = 0
        self.last_usage: Dict[str, int] = {}

        # ── 韧性组件：模型级熔断器（按需创建）+ 本地速率限制 ──
        self._breakers: Dict[str, CircuitBreaker] = {}
        try:
            rpm = int(get_config("api_rate_limit_rpm", 0) or 0)
        except (TypeError, ValueError):
            rpm = 0
        self._rate_limiter = RateLimiter(limit=rpm, window_seconds=60.0)

        self.client = None
        self._init_client()

    # ── token 用量采集 ──

    def _record_usage_dict(self, usage: Optional[Dict[str, Any]]) -> None:
        """累加一次响应的 token 用量（usage 为 dict 或 None，含 cached_tokens）"""
        if not usage:
            return
        p = int(usage.get("prompt_tokens", 0) or 0)
        c = int(usage.get("completion_tokens", 0) or 0)
        t = int(usage.get("total_tokens", 0) or (p + c))
        cached = int(usage.get("cached_tokens", 0) or 0)
        self.total_prompt_tokens += p
        self.total_completion_tokens += c
        self.total_tokens += t
        self.total_cached_tokens += cached
        self.total_api_calls += 1
        self.last_usage = {
            "prompt_tokens": p, "completion_tokens": c,
            "total_tokens": t, "cached_tokens": cached,
        }
        # 增量落盘到 stats.json（跨进程/会话累计）：使 TUI 交互路径的 token 也能在 /stats 看到
        if t > 0:
            try:
                from .utils import record_token_usage
                if cached > 0:
                    record_token_usage(p, c, t, cached_tokens=cached)
                else:
                    record_token_usage(p, c, t)
            except Exception:
                pass  # 落盘失败绝不影响主流程

    def _record_usage(self, response: Any) -> None:
        """从 OpenAI 响应对象读取 usage 并累加（无 usage 时静默跳过）"""
        usage = getattr(response, "usage", None)
        if usage is None:
            return
        parsed = extract_usage(usage)
        if parsed:
            self._record_usage_dict(parsed)

    def usage_summary(self) -> str:
        """本次进程累计 token 用量的可读摘要（含缓存命中）"""
        summary = (
            f"API 调用 {self.total_api_calls} 次，"
            f"token: 输入 {self.total_prompt_tokens:,} / "
            f"输出 {self.total_completion_tokens:,} / 合计 {self.total_tokens:,}"
        )
        if self.total_cached_tokens > 0:
            rate = (self.total_cached_tokens / self.total_prompt_tokens * 100
                    if self.total_prompt_tokens else 0.0)
            summary += f" / 缓存命中 {self.total_cached_tokens:,} ({rate:.1f}%)"
        return summary

    def reset_usage(self) -> None:
        """清零用量计数（供按任务统计）"""
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_tokens = 0
        self.total_cached_tokens = 0
        self.total_api_calls = 0
        self.last_usage = {}

    def _breaker_for(self, model_name: str) -> CircuitBreaker:
        """获取（并按需创建）某模型的熔断器（实例级，配置阈值/冷却秒数）"""
        breaker = self._breakers.get(model_name)
        if breaker is None:
            try:
                threshold = int(get_config("circuit_breaker_threshold", 5))
            except (TypeError, ValueError):
                threshold = 5
            try:
                cooldown = float(get_config("circuit_breaker_cooldown", 60))
            except (TypeError, ValueError):
                cooldown = 60.0
            breaker = CircuitBreaker(
                f"model:{model_name}",
                failure_threshold=threshold,
                cooldown_seconds=cooldown,
            )
            self._breakers[model_name] = breaker
        return breaker

    def _check_daily_quota(self) -> None:
        """每日 token 配额检查（api_daily_token_quota<=0 时不读盘、不限）"""
        try:
            quota = int(get_config("api_daily_token_quota", 0) or 0)
        except (TypeError, ValueError):
            quota = 0
        if quota <= 0:
            return
        try:
            from .utils import get_today_tokens
            used = int(get_today_tokens())
        except Exception:
            used = 0
        if used >= quota:
            err = QuotaExceeded(used, quota)
            _trace_emit("api_blocked", {
                "reason": "quota", "used": used, "quota": quota,
                "detail": str(err),
            })
            raise err

    def _init_client(self) -> None:
        """初始化 OpenAI 客户端"""
        if not HAS_OPENAI:
            return
        if not self.api_key:
            return
        try:
            self.client = OpenAI(
                api_key=self.api_key,
                base_url=self.api_base,
                timeout=CLIENT_TIMEOUT,
                max_retries=CLIENT_MAX_RETRIES,
            )
        except Exception as e:
            print(f"初始化 AI 客户端失败: {e}")

    def is_ready(self) -> Tuple[bool, str]:
        """检查客户端是否就绪"""
        if not HAS_OPENAI:
            return False, "缺少 openai 库，请执行: pip install openai"
        if not self.api_key:
            return False, "未配置 API Key，请执行: lank set"
        if not self.client:
            return False, "AI 客户端初始化失败"
        suffix = ""
        if self._config_warnings:
            suffix = "\n" + "\n".join(self._config_warnings)
        return True, "就绪" + suffix

    def set_model(self, name: str) -> None:
        """运行时切换模型（无需重建客户端）"""
        self.model = name
        self.temperature = float(get_config(
            "temperature",
            get_model_param(name, "temperature", 0.7),
        ))
        self.max_tokens = get_int(
            "max_tokens",
            get_model_param(name, "max_tokens", 8192),
        )

    def _build_system_prompt(self) -> str:
        """构建系统提示词（含跨会话记忆）"""
        base_prompt = get_config("system_prompt", "")
        tool_desc = get_tool_descriptions()
        prompt = build_system_prompt(base_prompt, tool_desc)

        # 注入跨会话记忆（记忆系统：画像 + 相关摘要，design.md §8.8）
        if get_config("memory_enabled", True):
            try:
                from .memory import get_relevant_context

                memory_text = get_relevant_context("")
                if memory_text:
                    prompt += "\n\n" + memory_text
            except Exception:
                pass  # 记忆注入失败不影响主流程

        notice = get_untrusted_notice()
        if notice:
            prompt += "\n" + notice

        # 技能索引（渐进式披露：只注入名称+描述，完整内容按需 load_skill）
        try:
            from .skills import get_skill_index_text
            skill_index = get_skill_index_text()
            if skill_index:
                prompt += "\n\n" + skill_index
        except Exception:
            pass

        return prompt

    def _format_error(self, error: Exception) -> str:
        """格式化错误信息（不暴露敏感信息）"""
        error_str = str(error)
        safe_base = _safe_display_url(self.api_base)

        if isinstance(error, (CircuitOpenError, RateLimitExceeded, QuotaExceeded)):
            return f"❌ {error}"
        if "Connection error" in error_str or "connection" in error_str.lower():
            lines = [
                "❌ 网络连接失败，请检查：",
                "  1. 网络是否正常连接",
                f"  2. API 地址是否正确 (当前: {safe_base})",
                "  3. 是否需要配置代理 (设置 HTTP_PROXY/HTTPS_PROXY 环境变量)",
            ]
            if self._config_warnings:
                lines.append("")
                lines.extend(self._config_warnings)
            return "\n".join(lines)
        if "Authentication" in error_str or "auth" in error_str.lower() or "401" in error_str:
            return "❌ API Key 认证失败，请检查 API Key 是否正确 (lank set set api_key 你的key)"
        if "Rate limit" in error_str or "429" in error_str:
            return "❌ 请求过于频繁，请稍后再试"
        if "timeout" in error_str.lower():
            return "❌ 请求超时，请检查网络连接或稍后再试"
        if "model" in error_str.lower() and "not found" in error_str.lower():
            return f"❌ 模型 '{self.model}' 不存在，请检查模型名称 (lank set set model 模型名)"

        return f"❌ AI 请求失败: {error_str}"

    # ── 底层 API 调用 ──

    def _create_completion(self, messages: List[Dict[str, Any]], *, stream: bool,
                           timeout: Optional[float] = None, retry: Optional[int] = None,
                           tool_names: Optional[List[str]] = None,
                           response_format: Optional[Dict[str, Any]] = None):
        """统一的 API 调用入口（429/5xx 退避重试 + 备用模型降级）

        Args:
            messages: 消息列表
            stream: 是否流式
            timeout: 单次请求超时（秒），None 用客户端默认
            retry: 重试次数覆盖，None 用配置 api_max_retries
            tool_names: 只向模型暴露这些工具；None 表示全部，[] 表示不提供工具
            response_format: 结构化输出参数（如 {"type":"json_object"}），None 不传
        """
        _check_active_budget()  # 任务级 token/时间预算：超限则不发起请求
        self._check_daily_quota()  # 每日 token 配额：超限不发起请求
        tools = get_all_tools(tool_names) if tool_names is not None else get_all_tools()
        _trace_emit("llm_request", {
            "model": self.model,
            "stream": bool(stream),
            "context": context_breakdown(messages, tools),
        })
        retries = retry if retry is not None else int(get_config("api_max_retries", 2))
        # 备用模型链：主模型重试耗尽（或命中可降级错误）后按配置顺序尝试
        raw_fallbacks = get_config("fallback_models", []) or []
        if isinstance(raw_fallbacks, str):
            raw_fallbacks = [raw_fallbacks]
        models: List[str] = [self.model]
        if isinstance(raw_fallbacks, (list, tuple)):
            for m in raw_fallbacks:
                name = str(m or "").strip()
                if name and name not in models:
                    models.append(name)
        # 流式默认请求 usage（末 chunk 携带）：否则流式路径 token 统计恒为 0，
        # /stats 与实际成本不可观测。部分兼容供应商不认此参数，命中后自动降级。
        use_stream_opts = stream

        def _issue(with_opts: bool, model_name: str):
            kwargs: Dict[str, Any] = dict(
                model=model_name,
                messages=messages,
                tools=tools if tools else None,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                stream=stream,
                timeout=timeout,
            )
            if stream and with_opts:
                kwargs["stream_options"] = {"include_usage": True}
            if response_format is not None:
                kwargs["response_format"] = response_format
            try:
                self._rate_limiter.acquire()
            except RateLimitExceeded as e:
                _trace_emit("api_blocked", {
                    "reason": "rate_limit", "limit": e.limit,
                    "retry_after": round(e.retry_after, 2), "detail": str(e),
                })
                raise
            return self.client.chat.completions.create(**kwargs)

        last_error: Optional[Exception] = None
        for model_idx, model_name in enumerate(models):
            if model_idx > 0:
                from_model = self.model
                reason = str(last_error)[:200] if last_error else ""
                logger.warning("模型 %s 请求失败，降级到备用模型 %s: %s",
                               from_model, model_name, reason)
                _trace_emit("model_fallback", {
                    "from": from_model, "to": model_name, "reason": reason,
                })
                try:
                    self.set_model(model_name)
                except Exception:
                    self.model = model_name
            breaker = self._breaker_for(self.model)
            delay = 1.0
            for attempt in range(retries + 1):
                if not breaker.allow():
                    remaining = breaker.remaining_cooldown()
                    err = CircuitOpenError(self.model, remaining)
                    last_error = err
                    _trace_emit("api_blocked", {
                        "reason": "circuit_open", "model": self.model,
                        "retry_after": round(remaining, 2),
                    })
                    if model_idx < len(models) - 1:
                        break  # 主模型熔断 → 尝试备用模型
                    raise err
                try:
                    try:
                        response = _issue(use_stream_opts, self.model)
                        breaker.record_success()
                        return response
                    except BadRequestError:
                        # 兼容供应商不支持 stream_options：去掉后原样重试一次
                        # （不消耗退避额度）；不影响 response_format 等其他参数
                        if stream and use_stream_opts:
                            use_stream_opts = False
                            response = _issue(False, self.model)
                            breaker.record_success()
                            return response
                        breaker.record_success()  # 服务可达，仅请求参数问题
                        raise
                except BadRequestError:
                    breaker.record_success()
                    raise
                except AuthenticationError:
                    # 认证失败不应重试（401 重试只会浪费等待时间），也不降级
                    breaker.record_success()  # 认证失败不等于服务不可用
                    raise
                except (RateLimitExceeded, QuotaExceeded, CircuitOpenError):
                    raise
                except _RETRYABLE_ERRORS as e:
                    breaker.record_failure()
                    last_error = e
                    if attempt >= retries:
                        if _should_fallback_model(e) and model_idx < len(models) - 1:
                            break  # 尝试下一个备用模型
                        raise
                    logger.warning("API 请求失败，第 %d 次重试: %s", attempt + 1, e)
                    time.sleep(delay)
                    delay *= 2
                except Exception as e:
                    if not isinstance(e, BadRequestError):
                        breaker.record_failure()
                    last_error = e
                    if _should_fallback_model(e) and model_idx < len(models) - 1:
                        break  # 如模型不存在/上下文超限等 400，尝试备用模型
                    raise
        raise last_error or RuntimeError("unreachable")

    def _context_budget_guard(self, system_msg: Dict[str, Any],
                              messages: List[Dict[str, Any]]) -> Optional[str]:
        """单步上下文字符预算护栏：超限返回警告文本，否则 None（防 token 炸弹）。

        预算 max_step_context_chars<=0 时禁用。纯本地判定，不联网。
        """
        budget = int(get_config("max_step_context_chars", 120000))
        if budget > 0 and _messages_char_len([system_msg] + messages) > budget:
            return (
                f"⚠️ 单步上下文已达字符预算上限 ({budget})，"
                "提前结束工具循环以避免超额消耗，请缩小任务范围或分批处理。"
            )
        return None

    def _execute_tool_calls(self, tool_calls: List[Dict[str, Any]],
                            messages: List[Dict[str, Any]],
                            on_tool_call: Optional[Callable],
                            confirm_tool: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
                            ) -> Tuple[bool, str]:
        """执行一轮工具调用，并把结果按 API 要求追加到 messages。

        首轮流式响应与后续非流式循环共用这一份实现（避免两处逻辑漂移）。

        Args:
            on_tool_call: UI 展示回调 (name, args, result=None)
            confirm_tool: 审批回调 (name, args) -> bool（来自 Interaction.confirm_tool）；
                          为 None 时兼容旧行为，用 on_tool_call(name, args) 做确认，
                          两者都无则拒绝执行（fail-closed）

        Returns:
            (terminal_reached, terminal_text)
            terminal_reached=True 表示本轮执行了终结型工具（如 submit_plan / step_done），
            调用方应立刻结束工具循环，不再请求模型生成收尾文本。
        """
        terminal_reached = False
        terminal_text = ""
        for tc in tool_calls:
            tc_id = tc.get("id", "")
            func = tc.get("function") or {}
            func_name = func.get("name", "")
            raw_args = func.get("arguments") or "{}"
            try:
                func_args = json.loads(raw_args)
            except json.JSONDecodeError:
                logger.warning("工具 %s 参数 JSON 解析失败: %.200s", func_name, raw_args)
                func_args = {}
            if not isinstance(func_args, dict):
                func_args = {}

            hint = str(func_args.get("command", "")) if func_name == "execute_command" else ""
            args_preview = _trace_preview(func_args, 300)
            started = time.time()
            _trace_emit("tool_call", {
                "name": func_name,
                "args_preview": args_preview,
                "id": tc_id,
            })
            if needs_confirmation(func_name, hint) and self.safe_mode \
                    and not get_config("test_mode", False):
                source = "interaction"
                try:
                    if confirm_tool is not None:
                        proceed = bool(confirm_tool(func_name, func_args))
                    elif on_tool_call is not None:
                        # 兼容旧调用：未注入 Interaction 时仍用回调做确认
                        source = "legacy_callback"
                        proceed = bool(on_tool_call(func_name, func_args))
                    else:
                        source = "no_handler"
                        proceed = False
                except Exception as e:
                    logger.warning("工具确认回调异常，按拒绝处理（%s）: %s", func_name, e)
                    proceed = False
                _trace_emit("approval", {
                    "kind": "tool",
                    "name": func_name,
                    "approved": bool(proceed),
                    "source": source,
                })
                if not proceed:
                    content = ("操作已取消（无确认回调，安全模式拒绝）"
                               if source == "no_handler" else "操作已取消")
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": content,
                    })
                    reason = ("no_confirmation_handler"
                              if source == "no_handler" else "user_rejected")
                    _trace_emit("tool_denied", {
                        "name": func_name,
                        "args_preview": args_preview,
                        "reason": reason,
                        "source": source,
                    })
                    if source == "no_handler":
                        logger.warning("无确认回调，拒绝执行需确认的工具: %s", func_name)
                    continue

            res = execute_tool_result(func_name, func_args)
            ok, result = res.ok, res.text()
            # 外部内容不可信边界：只包裹成功的外部工具结果；错误信息是运行层生成，
            # 保持原样以便模型看清错误码/提示。展示回调与终结文本始终为原始结果
            if ok:
                tool_content, untrusted_marked = prepare_tool_message(func_name, result)
            else:
                tool_content, untrusted_marked = result, False
            err_code = res.error.code if res.error is not None else ""
            _trace_emit("tool_result", {
                "name": func_name,
                "ok": bool(ok),
                "duration_ms": int((time.time() - started) * 1000),
                "result_preview": _trace_preview(result, 400),
                "untrusted_marked": untrusted_marked,
                "error_code": err_code,
                "attempts": res.attempts,
                "cached": bool(res.cached),
            })

            if on_tool_call:
                on_tool_call(func_name, func_args, result)

            messages.append({
                "role": "tool",
                "tool_call_id": tc_id,
                "content": tool_content,
            })

            info = get_tool(func_name)
            if ok and info and info.get("terminal"):
                terminal_reached = True
                terminal_text = result
        return terminal_reached, terminal_text

    def _run_tool_loop(
        self,
        messages: List[Dict[str, Any]],
        system_msg: Dict[str, Any],
        on_tool_call: Optional[Callable],
        tool_names: Optional[List[str]] = None,
        confirm_tool: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
    ) -> Tuple[str, List[Dict[str, Any]]]:
        """非流式工具调用循环

        在首轮 tool_calls 已追加到 messages 之后调用。
        顺序严格保证：assistant(tool_calls) → tool(result) → ... → assistant(final)
        若本轮执行到终结型工具（terminal=True），直接返回其结果，省去一次收尾请求。

        Returns:
            (final_text_content, updated_messages)
        """
        # 发送当前 messages（含首轮 tool_calls + tool results）获取下一轮响应
        # 护栏也覆盖首轮：首条工具结果可能已把上下文撑爆
        warning = self._context_budget_guard(system_msg, messages)
        if warning:
            messages.append({"role": "assistant", "content": warning})
            return warning, messages
        response = self._create_completion(
            [system_msg] + messages, stream=False, tool_names=tool_names,
        )
        self._record_usage(response)
        choice = response.choices[0]
        assistant_msg = choice.message

        tool_round = 1
        max_rounds = get_int("max_tool_rounds", MAX_TOOL_CALL_ROUNDS)
        while assistant_msg.tool_calls and tool_round < max_rounds:
            tool_round += 1

            # ⭐ 必须先把 assistant（含 tool_calls）追加到 messages，
            #    然后再追加 tool results，否则 API 报错：
            #    "tool must be a response to a preceding tool_calls"
            tool_calls = [_build_tool_call_dict(tc) for tc in assistant_msg.tool_calls]
            messages.append({
                "role": "assistant",
                "content": assistant_msg.content or "",
                "tool_calls": tool_calls,
            })

            done, terminal_text = self._execute_tool_calls(
                tool_calls, messages, on_tool_call, confirm_tool=confirm_tool,
            )
            if done:
                return terminal_text, messages

            # 继续获取下一轮
            # ── 稳健性护栏：单步上下文字符预算超限则早停，防 token 炸弹 ──
            warning = self._context_budget_guard(system_msg, messages)
            if warning:
                messages.append({"role": "assistant", "content": warning})
                return warning, messages

            response = self._create_completion(
                [system_msg] + messages, stream=False, tool_names=tool_names,
            )
            self._record_usage(response)
            choice = response.choices[0]
            assistant_msg = choice.message

        # ── 达到上限但仍需工具调用 → 追加警告，不追加未执行的 tool_calls ──
        if tool_round >= max_rounds and assistant_msg.tool_calls:
            warning = (
                f"⚠️ 已达到最大工具调用轮次 ({max_rounds})，"
                "请简化你的请求或分步执行。"
            )
            messages.append({"role": "assistant", "content": warning})
            return warning, messages

        # ── 正常结束：无工具调用，追加最终回复 ──
        messages.append({
            "role": "assistant",
            "content": assistant_msg.content or "",
        })
        return assistant_msg.content or "", messages

    # ── 结构化输出（API 工程：response_format + 自动降级 + 解析校验） ──

    def structured_complete(
        self,
        messages: List[Dict[str, Any]],
        schema: Optional[Dict[str, Any]] = None,
        *,
        name: str = "response",
        system_prompt: Optional[str] = None,
        timeout: Optional[float] = None,
        retry: Optional[int] = None,
        validate: bool = True,
        mode: Optional[str] = None,
    ) -> Tuple[bool, Any, str]:
        """要求模型返回 JSON，并解析/校验为结构化数据

        降级链（由配置 `structured_output_mode` 决定起点）：
          json_schema → json_object → none（仅提示词约束）
        供应商对 response_format 返回 400 时自动降级并记录 trace
        `structured_output_degraded`。

        Args:
            messages: 对话消息（不含 system）
            schema: JSON Schema（dict，可选；为空则仅要求合法 JSON）
            name: json_schema 模式下的 schema 名称
            system_prompt: 自定义系统提示词（默认用内置构建）
            timeout / retry: 透传给单次请求
            validate: 是否用 `validate_json_schema` 做最小正确性校验
            mode: 覆盖配置的起始模式（json_schema / json_object / none）

        Returns:
            (success, data, error)；失败时 data=None、error 为原因
        """
        ready, msg = self.is_ready()
        if not ready:
            return False, None, msg
        if schema is not None and not isinstance(schema, dict):
            return False, None, "schema 必须是 dict"

        requested = str(mode or get_config("structured_output_mode", "json_schema")
                        or "json_schema").strip().lower()
        if requested == "none":
            chain = ["none"]
        elif requested == "json_object":
            chain = ["json_object", "none"]
        else:
            requested = "json_schema"
            chain = ["json_schema", "json_object", "none"]
        safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", str(name or "response"))[:48] or "response"

        base_prompt = system_prompt or self._build_system_prompt()
        system_msg = {
            "role": "system",
            "content": base_prompt + (
                "\n\n## 结构化输出要求\n只输出一个合法 JSON"
                + ("，必须符合给定的 JSON Schema" if schema is not None else "")
                + "；不要输出 Markdown 代码块、解释或前后缀文字。"
            ),
        }

        last_error = ""
        for idx, fmt_mode in enumerate(chain):
            response_format: Optional[Dict[str, Any]] = None
            if fmt_mode == "json_schema" and schema is not None:
                response_format = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": safe_name,
                        "schema": schema,
                        "strict": bool(get_config("structured_output_strict", True)),
                    },
                }
            elif fmt_mode == "json_object":
                response_format = {"type": "json_object"}

            try:
                response = self._create_completion(
                    [system_msg] + messages,
                    stream=False,
                    timeout=timeout,
                    retry=retry,
                    response_format=response_format,
                )
                self._record_usage(response)
                assistant_msg = response.choices[0].message
                content = assistant_msg.content or ""
                ok, data, err = parse_json_content(content)
                if ok and validate and schema is not None:
                    err = validate_json_schema(data, schema)
                    if err:
                        ok = False
                if ok:
                    return True, data, ""
                last_error = err or "结构化输出校验失败"
                logger.warning("结构化输出解析/校验失败（mode=%s）: %s",
                               fmt_mode, last_error)
                return False, None, last_error
            except Exception as e:
                if _is_bad_request_error(e) and idx < len(chain) - 1:
                    next_mode = chain[idx + 1]
                    logger.warning("供应商不支持结构化输出 mode=%s，降级到 %s: %s",
                                   fmt_mode, next_mode, e)
                    _trace_emit("structured_output_degraded", {
                        "from": fmt_mode,
                        "to": next_mode,
                        "reason": str(e)[:200],
                    })
                    last_error = str(e)
                    continue
                return False, None, self._format_error(e)
        return False, None, last_error or "结构化输出失败"

    # ── 公开接口 ──

    def chat(
        self,
        messages: List[Dict[str, Any]],
        stream: bool = True,
        on_tool_call: Optional[Callable] = None,
        on_text: Optional[Callable] = None,
        system_prompt: Optional[str] = None,
        tool_names: Optional[List[str]] = None,
        confirm_tool: Optional[Callable[[str, Dict[str, Any]], bool]] = None,
    ) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """与 AI 对话

        Args:
            messages: 对话历史（不含 system message）
            stream:   True → 流式输送到 on_text；False → 一次性返回
            on_tool_call: 工具调用展示回调 (name, args, result=None) -> bool（旧用法也用于确认）
            on_text:      文本回调 (delta: str)，流式模式下每个 token 调用一次
            system_prompt: 自定义系统提示词（默认用内置构建；Agent 各阶段传入专用提示词）
            tool_names:   仅向模型暴露指定工具（按阶段裁剪，降低每次请求的 schema token）
            confirm_tool: 工具审批回调 (name, args) -> bool（来自 Interaction.confirm_tool）

        Returns:
            (success, final_response, updated_messages)
        """
        ready, msg = self.is_ready()
        if not ready:
            return False, msg, messages

        system_msg = {
            "role": "system",
            "content": system_prompt or self._build_system_prompt(),
        }

        try:
            # ── 首次请求：流式 ──
            if stream:
                stream_resp = self._create_completion(
                    [system_msg] + messages, stream=True, tool_names=tool_names,
                )
                content, tool_calls, usage = _accumulate_stream(stream_resp, on_text=on_text)
                self._record_usage_dict(usage)
            else:
                response = self._create_completion(
                    [system_msg] + messages, stream=False, tool_names=tool_names,
                )
                self._record_usage(response)
                choice = response.choices[0]
                assistant_msg = choice.message
                content = assistant_msg.content or ""
                tool_calls = []
                if assistant_msg.tool_calls:
                    tool_calls = [_build_tool_call_dict(tc) for tc in assistant_msg.tool_calls]
                if on_text and content:
                    on_text(content)

            # ── 记录 assistant 消息 ──
            assistant_entry: Dict[str, Any] = {"role": "assistant", "content": content}
            if tool_calls:
                assistant_entry["tool_calls"] = tool_calls
            messages.append(assistant_entry)

            # ── 如果没有工具调用，直接返回 ──
            if not tool_calls:
                return True, content, messages

            # ── 首轮工具执行（终结型工具直接收尾，不再多请求一轮） ──
            done, terminal_text = self._execute_tool_calls(
                tool_calls, messages, on_tool_call, confirm_tool=confirm_tool,
            )
            if done:
                return True, terminal_text, messages

            # ── 工具循环（非流式处理中间轮次） ──
            final_content, messages = self._run_tool_loop(
                messages, system_msg, on_tool_call,
                tool_names=tool_names, confirm_tool=confirm_tool,
            )

            return True, final_content, messages

        except AuthenticationError:
            return False, "❌ API Key 认证失败，请检查 API Key 是否正确 (lank set set api_key 你的key)", messages
        except RateLimitError:
            return False, "❌ 请求过于频繁，请稍后再试", messages
        except APIConnectionError:
            safe_base = _safe_display_url(self.api_base)
            lines = [
                "❌ 网络连接失败，请检查：",
                "  1. 网络是否正常连接",
                f"  2. API 地址是否正确 (当前: {safe_base})",
                "  3. 是否需要配置代理 (设置 HTTP_PROXY/HTTPS_PROXY 环境变量)",
            ]
            if self._config_warnings:
                lines.append("")
                lines.extend(self._config_warnings)
            return False, "\n".join(lines), messages
        except APIError as e:
            return False, f"❌ API 错误: {e}", messages
        except Exception as e:
            budget_msg = _budget_error_message(e)
            if budget_msg:
                return False, budget_msg, messages
            return False, self._format_error(e), messages

    def complete(
        self,
        messages: List[Dict[str, Any]],
        system_prompt: Optional[str] = None,
        timeout: Optional[float] = None,
        retry: Optional[int] = None,
        tool_names: Optional[List[str]] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """单轮非流式补全（供 Agent 框架使用，不执行工具循环）

        模型仍可调用工具（默认全部注册工具可见；可用 tool_names 按阶段裁剪），
        但本方法不执行工具，调用方（planner/executor/reviewer）自行解析 tool_calls。

        Args:
            messages: 对话消息（不含 system message）
            system_prompt: 自定义系统提示词（默认用内置构建）
            timeout: 单次请求超时（秒），None 用客户端默认
            retry: 重试次数覆盖，None 用配置 api_max_retries
            tool_names: 仅向模型暴露指定工具（如审核阶段只给 submit_review）

        Returns:
            (success, content, 完整消息列表)
        """
        ready, msg = self.is_ready()
        if not ready:
            return False, msg, messages

        system_msg = {
            "role": "system",
            "content": system_prompt or self._build_system_prompt(),
        }
        try:
            response = self._create_completion(
                [system_msg] + messages, stream=False,
                timeout=timeout, retry=retry, tool_names=tool_names,
                response_format=response_format,
            )
            self._record_usage(response)
            assistant_msg = response.choices[0].message
            content = assistant_msg.content or ""
            entry: Dict[str, Any] = {"role": "assistant", "content": content}
            if assistant_msg.tool_calls:
                entry["tool_calls"] = [
                    _build_tool_call_dict(tc) for tc in assistant_msg.tool_calls
                ]
            messages.append(entry)
            return True, content, messages
        except AuthenticationError:
            return False, "❌ API Key 认证失败，请检查 API Key 是否正确 (lank set set api_key 你的key)", messages
        except RateLimitError:
            return False, "❌ 请求过于频繁，请稍后再试", messages
        except APIConnectionError:
            safe_base = _safe_display_url(self.api_base)
            lines = [
                "❌ 网络连接失败，请检查：",
                "  1. 网络是否正常连接",
                f"  2. API 地址是否正确 (当前: {safe_base})",
                "  3. 是否需要配置代理 (设置 HTTP_PROXY/HTTPS_PROXY 环境变量)",
            ]
            if self._config_warnings:
                lines.append("")
                lines.extend(self._config_warnings)
            return False, "\n".join(lines), messages
        except Exception as e:
            budget_msg = _budget_error_message(e)
            if budget_msg:
                return False, budget_msg, messages
            return False, self._format_error(e), messages


def simple_chat(user_input: str, history: Optional[List[Dict]] = None) -> None:
    """简单的对话入口（用于命令行直接对话）"""
    if history is None:
        history = []

    client = AIClient()
    ready, msg = client.is_ready()
    if not ready:
        print(f"❌ {msg}")
        return

    history.append({"role": "user", "content": user_input})

    def on_tool_call(name, args, result=None):
        if result is None:
            print(f"\n🔧 AI 想要调用工具: [bold]{name}[/bold]")
            print(f"   参数: {json.dumps(args, ensure_ascii=False)}")
            ans = input("   是否允许? [Y/n]: ").strip().lower()
            return ans not in ("n", "no")
        else:
            print(f"\n🔧 工具 [{name}] 执行结果:")
            print(f"   {result[:200]}{'...' if len(result) > 200 else ''}")
            return True

    def on_text(text):
        if text:
            print(text, end="", flush=True)

    print("\n🤖 ", end="", flush=True)
    success, response, history = client.chat(
        messages=history,
        stream=True,
        on_tool_call=on_tool_call,
        on_text=on_text,
    )
    print()  # 换行

    if not success:
        print(f"❌ {response}")
