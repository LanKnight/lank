"""
工具注册与调度模块
管理所有可用的工具，供 AI 调用

工具元数据（v2）：
  - category:      工具分类（file / command / system / todo / plan / question / memory）
  - danger_level:  危险等级（0=只读 1=写文件 2=破坏性 3=执行命令）
  - approval:      确认策略（"none" 自动 / "confirm" 询问 / "whitelist" 白名单免确认）
  - terminal:      是否终结型工具（成功后工具循环立即结束）
  - untrusted_output: 输出是否按不可信外部数据处理（默认 True；喂回模型时会被
                     包裹不可信标记，防间接提示词注入；控制类/本地计算工具设 False）
  - metadata:      扩展元数据（如 MCP 工具的 mcp_server / mcp_tool 来源）
  - timeout:       单工具超时秒数（None/0 表示不额外计时；由线程 join 检测，
                   无法强杀阻塞线程，外部调用仍应有协议级超时）
  - retryable:     工具失败是否可能瞬时恢复（需同时 readonly 或 idempotent 才会自动重试）
  - readonly:      只读工具（无副作用）
  - idempotent:    幂等工具（重复调用结果一致；只读工具默认视为幂等）
"""

import hashlib
import json
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from ..config import get_config, get_working_dir
from ..logs import get_logger
from .errors import (
    ToolError,
    ToolErrorInfo,
    ToolTimeoutError,
    WorkspaceSandboxError,
)

logger = get_logger("tools")


def _emit_trace(event_type: str, data: Dict[str, Any]) -> None:
    """向当前活动 run 的 trace 发事件（无活动 trace 时静默 no-op）"""
    try:
        from ..agent.trace import emit_event
        emit_event(event_type, data)
    except Exception:
        pass

# 工具注册表
_tool_registry: Dict[str, Dict[str, Any]] = {}
# 注册后不变的内容缓存（注册/变更时失效）
_tool_desc_cache: Optional[str] = None
_tool_schema_cache: Optional[List[Dict[str, Any]]] = None

# 白名单文件 ~/.lank/allowlist.json
ALLOWLIST_FILE = Path.home() / ".lank" / "allowlist.json"

def _check_type(pname: str, ptype: str, value: Any) -> Optional[str]:
    """类型检查（bool 不能冒充 int/number）"""
    if value is None:
        return None
    if ptype == "string":
        if not isinstance(value, str):
            return f"参数 {pname} 类型错误: 期望 string, 实际 {type(value).__name__}"
    elif ptype == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return f"参数 {pname} 类型错误: 期望 integer, 实际 {type(value).__name__}"
    elif ptype == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"参数 {pname} 类型错误: 期望 number, 实际 {type(value).__name__}"
    elif ptype == "boolean":
        if not isinstance(value, bool):
            return f"参数 {pname} 类型错误: 期望 boolean, 实际 {type(value).__name__}"
    elif ptype == "array":
        if not isinstance(value, list):
            return f"参数 {pname} 类型错误: 期望 array, 实际 {type(value).__name__}"
    elif ptype == "object":
        if not isinstance(value, dict):
            return f"参数 {pname} 类型错误: 期望 object, 实际 {type(value).__name__}"
    return None


def register_tool(
    name: str,
    description: str,
    func: Callable,
    parameters: List[Dict[str, Any]],
    requires_approval: bool = False,
    category: str = "misc",
    danger_level: int = 0,
    approval: str = "",
    terminal: bool = False,
    untrusted_output: bool = True,
    metadata: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
    retryable: bool = False,
    readonly: bool = False,
    idempotent: Optional[bool] = None,
) -> None:
    """注册一个工具

    Args:
        name: 工具名
        description: 工具描述
        func: 工具函数
        parameters: 参数 schema（name/type/description/required）
        requires_approval: 是否需用户确认（旧字段，兼容）
        category: 工具分类
        danger_level: 危险等级 0-3
        approval: 确认策略 none/confirm/whitelist；缺省由 requires_approval 推导
        terminal: 终结型工具——执行成功后工具循环立即结束，不再多请求一轮最终回复
        untrusted_output: 输出是否为不可信外部内容（默认 True，喂回模型时加边界标记）
        metadata: 扩展元数据（如 MCP 工具来源），不进入 schema
        timeout: 单工具超时秒数（None/0 不限；超时返回结构化 timeout 错误）
        retryable: 失败是否可重试（执行层还要求 readonly 或 idempotent 才真正重试）
        readonly: 是否只读工具
        idempotent: 是否幂等；None 时只读工具视为幂等，其余为 False
    """
    if not approval:
        approval = "confirm" if requires_approval else "none"
    try:
        timeout_value: Optional[float] = float(timeout) if timeout not in (None, "") else None
        if timeout_value is not None and timeout_value <= 0:
            timeout_value = None
    except (TypeError, ValueError):
        timeout_value = None
    _tool_registry[name] = {
        "name": name,
        "description": description,
        "function": func,
        "parameters": parameters,
        "requires_approval": requires_approval,
        "category": category,
        "danger_level": danger_level,
        "approval": approval,
        "terminal": terminal,
        "untrusted_output": bool(untrusted_output),
        "metadata": dict(metadata or {}),
        "timeout": timeout_value,
        "retryable": bool(retryable),
        "readonly": bool(readonly),
        "idempotent": bool(readonly) if idempotent is None else bool(idempotent),
    }
    _invalidate_tool_cache()


def unregister_tool(name: str) -> bool:
    """注销一个工具（MCP 重载/测试清理用；内置工具一般不需要）"""
    if name in _tool_registry:
        del _tool_registry[name]
        _invalidate_tool_cache()
        return True
    return False


def _invalidate_tool_cache() -> None:
    """注册表变化时失效派生缓存"""
    global _tool_desc_cache, _tool_schema_cache
    _tool_desc_cache = None
    _tool_schema_cache = None


def get_tool(name: str) -> Optional[Dict[str, Any]]:
    """获取工具信息"""
    return _tool_registry.get(name)


def get_tool_names() -> List[str]:
    """所有已注册工具名（保持注册顺序，保证工具 schema 前缀稳定利于上下文缓存）"""
    return list(_tool_registry.keys())


def get_all_tools(tool_names: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """获取工具 schema（用于 API 调用；缓存，注册后不变）

    Args:
        tool_names: 只下发指定工具（按注册顺序过滤）；None 表示全部。
                    按阶段裁剪可显著减少每次请求重复下发的 schema token。
    """
    global _tool_schema_cache
    if _tool_schema_cache is None:
        tools = []
        for name, info in _tool_registry.items():
            tools.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": info["description"],
                    "parameters": {
                        "type": "object",
                        "properties": {
                            p["name"]: {
                                "type": p.get("type", "string"),
                                "description": p.get("description", ""),
                            }
                            for p in info["parameters"]
                        },
                        "required": [p["name"] for p in info["parameters"] if p.get("required", True)],
                    },
                },
            })
        _tool_schema_cache = tools
    if tool_names is None:
        return list(_tool_schema_cache)
    wanted = set(tool_names)
    return [t for t in _tool_schema_cache if t["function"]["name"] in wanted]


def get_tool_descriptions() -> str:
    """获取工具描述文本（用于系统提示词；缓存，注册后不变）

    精简为一行一工具：完整参数类型/说明已由 API 原生 tools schema 下发，
    系统提示词 里再堆一份长描述是重复开销，且每步每轮都重发——直接影响 token 成本。
    """
    global _tool_desc_cache
    if _tool_desc_cache is not None:
        return _tool_desc_cache
    if not _tool_registry:
        _tool_desc_cache = ""
        return ""

    lines = ["\n## 可用工具（参数类型见工具定义，直接调用即可）", ""]
    for name, info in _tool_registry.items():
        params = ", ".join(
            p["name"] + ("" if p.get("required", True) else "?")
            for p in info["parameters"]
        )
        note = "（需确认）" if info["approval"] != "none" else ""
        lines.append(f"- {name}: {info['description']} [{params}]{note}")

    result = "\n".join(lines)
    _tool_desc_cache = result
    return result


def _validate_arguments(info: Dict[str, Any], arguments: Dict[str, Any]) -> Optional[str]:
    """轻量参数校验：必填 + 类型。返回错误信息或 None"""
    for p in info["parameters"]:
        pname = p["name"]
        ptype = p.get("type", "string")
        required = p.get("required", True)

        if pname not in arguments:
            if required:
                return f"缺少必填参数: {pname}"
            continue

        err = _check_type(pname, ptype, arguments[pname])
        if err:
            return err
    return None


def _truncate_result(result: str, limit: Optional[int] = None) -> str:
    """工具结果截断（首尾保留，防止上下文爆炸且不错过结尾关键信息）"""
    from ..utils import smart_truncate
    if limit is None:
        limit = int(get_config("tool_output_limit", 4096))
    return smart_truncate(result, limit)


# 幂等写工具的结果缓存（key = 工具名 + 工作目录 + 规范化参数；仅缓存成功结果）
_idempotency_cache: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
_idempotency_lock = threading.Lock()


def _idempotency_key(name: str, arguments: Dict[str, Any]) -> str:
    try:
        canonical = json.dumps(arguments, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        canonical = str(arguments)
    try:
        workspace = str(get_working_dir())
    except Exception:
        workspace = ""
    raw = f"{name}\0{workspace}\0{canonical}".encode("utf-8", errors="replace")
    return hashlib.sha256(raw).hexdigest()[:32]


def _idempotency_get(key: str, ttl: float, now: float) -> Optional[str]:
    with _idempotency_lock:
        entry = _idempotency_cache.get(key)
        if not entry:
            return None
        if now - float(entry.get("created_at", 0.0)) > ttl:
            _idempotency_cache.pop(key, None)
            return None
        _idempotency_cache.move_to_end(key)
        return str(entry.get("output", ""))


def _idempotency_put(key: str, output: str, max_entries: int) -> None:
    with _idempotency_lock:
        _idempotency_cache[key] = {"output": output, "created_at": time.time()}
        _idempotency_cache.move_to_end(key)
        limit = max(1, int(max_entries or 256))
        while len(_idempotency_cache) > limit:
            _idempotency_cache.popitem(last=False)


def clear_tool_idempotency_cache() -> None:
    """清空幂等结果缓存（测试/运维用）"""
    with _idempotency_lock:
        _idempotency_cache.clear()


def tool_idempotency_cache_size() -> int:
    with _idempotency_lock:
        return len(_idempotency_cache)


@dataclass
class ToolExecutionResult:
    """结构化工具执行结果（execute_tool_result 返回；execute_tool 兼容包装它）"""
    ok: bool
    output: str = ""
    error: Optional[ToolErrorInfo] = None
    tool: str = ""
    attempts: int = 1
    duration_ms: int = 0
    cached: bool = False

    def text(self) -> str:
        if self.ok:
            return self.output
        return self.error.format() if self.error is not None else ""


def _run_with_timeout(info: Dict[str, Any], arguments: Dict[str, Any]) -> Any:
    """按工具 timeout 元数据执行：超时抛 ToolTimeoutError

    说明：Python 线程无法被强杀，这里的超时是「等待上限」——超时后立即返回
    结构化 timeout 错误，后台守护线程可能继续运行到自然结束。外部调用
    （如 MCP / 命令子进程）仍应自带协议级/进程级超时。
    """
    func = info["function"]
    timeout = info.get("timeout")
    if not timeout:
        return func(**arguments)
    box: Dict[str, Any] = {}

    def _target() -> None:
        try:
            box["value"] = func(**arguments)
        except BaseException as e:  # noqa: BLE001 - 原样带回调用线程
            box["error"] = e

    t = threading.Thread(target=_target, daemon=True,
                         name=f"lank-tool-{info.get('name', '')}")
    t.start()
    t.join(float(timeout))
    if t.is_alive():
        raise ToolTimeoutError(float(timeout), info.get("name", ""))
    if "error" in box:
        raise box["error"]
    return box.get("value", "")


def execute_tool_result(name: str, arguments: Dict[str, Any]) -> ToolExecutionResult:
    """执行工具调用并返回结构化结果（错误码/提示/重试次数/耗时）

    容错策略：
      - 参数校验失败 / 未知工具 / 沙箱拒绝 → 不重试，返回对应 error.code；
      - 工具声明 timeout 时按元数据限时等待，超时返回 code="timeout"（retryable=True）；
      - 工具声明 retryable=True 且（readonly 或 idempotent）且失败 retryable 时，
        按配置 tool_max_retries（默认 1，0=不重试）自动重试；非幂等工具不会自动重试，
        防重复副作用；
      - 工具可抛 `ToolError` 携带 code/hint/retryable 来做业务级错误分类。
    """
    started = time.time()

    def _elapsed() -> int:
        return int((time.time() - started) * 1000)

    info = get_tool(name)
    if not info:
        err = ToolErrorInfo("unknown_tool", f"未知工具 '{name}'",
                            hint="请使用已注册的工具名")
        return ToolExecutionResult(False, error=err, tool=name, attempts=1, duration_ms=0)

    err_msg = _validate_arguments(info, arguments)
    if err_msg:
        logger.warning("工具 %s 参数校验失败: %s", name, err_msg)
        return ToolExecutionResult(
            False,
            error=ToolErrorInfo("invalid_arguments", err_msg,
                                hint="请检查参数名称与类型"),
            tool=name, attempts=1, duration_ms=_elapsed(),
        )

    try:
        max_retries = max(0, int(get_config("tool_max_retries", 1)))
    except (TypeError, ValueError):
        max_retries = 1
    safe_retry = bool(info.get("readonly") or info.get("idempotent"))
    max_attempts = (1 + max_retries) if (info.get("retryable") and safe_retry) else 1

    # 幂等写工具结果缓存：重复调用（同工具 + 同工作区 + 同参数）直接返回成功结果，
    # 避免模型重试/重复规划造成重复副作用；只读工具不缓存（防读到过期文件）
    idem_key = ""
    if info.get("idempotent") and not info.get("readonly"):
        try:
            idem_enabled = bool(get_config("tool_idempotency_enabled", True))
        except Exception:
            idem_enabled = False
        if idem_enabled:
            try:
                ttl = float(get_config("tool_idempotency_ttl", 300) or 0)
            except (TypeError, ValueError):
                ttl = 300.0
            if ttl > 0:
                idem_key = _idempotency_key(name, arguments)
                cached = _idempotency_get(idem_key, ttl, time.time())
                if cached is not None:
                    _emit_trace("tool_idempotent_hit", {
                        "name": name, "key": idem_key, "chars": len(cached),
                    })
                    logger.info("幂等缓存命中: 工具 %s（跳过重复执行）", name)
                    return ToolExecutionResult(
                        True, output=cached, tool=name, attempts=1,
                        duration_ms=_elapsed(), cached=True,
                    )

    last_error: Optional[ToolErrorInfo] = None
    attempts = 0

    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        try:
            result = _run_with_timeout(info, arguments)
            text = str(result)
            logger.info("工具调用: %s args=%s", name,
                        json.dumps(arguments, ensure_ascii=False)[:300])
            limit = int(get_config("tool_output_limit", 4096))
            out = _truncate_result(text, limit)
            if len(out) < len(text):
                _emit_trace("tool_truncated", {
                    "tool": name,
                    "raw_chars": len(text),
                    "kept_chars": len(out),
                    "limit": limit,
                })
            if idem_key:
                try:
                    max_entries = int(get_config("tool_idempotency_cache_max", 256) or 256)
                except (TypeError, ValueError):
                    max_entries = 256
                _idempotency_put(idem_key, out, max_entries)
            return ToolExecutionResult(
                True, output=out, tool=name, attempts=attempt, duration_ms=_elapsed(),
            )
        except WorkspaceSandboxError as e:
            # 工作区沙箱拒绝：fail-closed（ok=False）并写入 trace 供回放/审计
            logger.warning("工作区沙箱拒绝: 工具 %s 访问越界路径 %s", name, e.path)
            _emit_trace("sandbox_denied", {
                "tool": name,
                "path": e.path,
                "workspace": e.workspace,
                "reason": e.reason,
            })
            return ToolExecutionResult(
                False,
                error=ToolErrorInfo("sandbox_denied", f"⛔ {e}"),
                tool=name, attempts=attempt, duration_ms=_elapsed(),
            )
        except ToolTimeoutError as e:
            last_error = ToolErrorInfo(
                "timeout",
                f"工具执行超时（{e.timeout:g}s）: {name}",
                hint="可检查工具 timeout 元数据或外部服务状态；仅只读/幂等且 retryable 的工具会自动重试",
                retryable=True,
            )
            logger.warning("工具 %s 执行超时（%.2fs）", name, e.timeout)
        except ToolError as e:
            last_error = e.info
            logger.warning("工具 %s 返回错误 [%s]: %s", name,
                           last_error.code, last_error.message)
        except Exception as e:
            logger.exception("工具 %s 执行异常", name)
            last_error = ToolErrorInfo(
                "execution_error",
                f"工具执行错误: {e}",
                retryable=bool(info.get("retryable")),
            )

        if attempt < max_attempts and last_error is not None and last_error.retryable:
            logger.warning("工具 %s 第 %d 次失败，准备重试（最多 %d 次）: [%s] %s",
                           name, attempt, max_attempts - 1,
                           last_error.code, last_error.message)
            _emit_trace("tool_retry", {
                "name": name,
                "attempt": attempt,
                "max_attempts": max_attempts,
                "error_code": last_error.code,
                "message": last_error.message[:200],
            })
            continue
        break

    if last_error is None:
        last_error = ToolErrorInfo("execution_error", "工具执行失败（未知错误）")
    return ToolExecutionResult(
        False, error=last_error, tool=name, attempts=attempts, duration_ms=_elapsed(),
    )


def execute_tool(name: str, arguments: Dict[str, Any]) -> Tuple[bool, str]:
    """执行工具调用（兼容旧接口：返回 (ok, text)；结构化错误用 execute_tool_result）

    Returns:
        (success, result_message)
    """
    res = execute_tool_result(name, arguments)
    return res.ok, res.text()


def needs_approval(name: str) -> bool:
    """检查工具是否需要用户确认（考虑白名单，兼容旧接口）"""
    return needs_confirmation(name, "")


def needs_confirmation(name: str, arg_hint: str = "") -> bool:
    """检查工具调用是否需要用户确认（白名单命中则免确认）

    Args:
        name: 工具名
        arg_hint: 参数提示（execute_command 传命令文本，用于命令白名单匹配）
    """
    info = get_tool(name)
    if info is None:
        return False
    approval = info.get("approval", "none")
    if approval == "none":
        return False
    # 任何需要确认的工具，命中白名单（工具名或命令前缀）则免确认
    if _is_allowlisted(name, arg_hint):
        return False
    return True


# ── 白名单（~/.lank/allowlist.json） ──

def _load_allowlist() -> Dict[str, Any]:
    """加载白名单（损坏/顶层非 dict 时返回空）"""
    if ALLOWLIST_FILE.exists():
        try:
            with open(ALLOWLIST_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (json.JSONDecodeError, IOError, AttributeError):
            return {}
    return {}


def _save_allowlist(data: Dict[str, Any]) -> None:
    """保存白名单（复用原子写：临时文件带随机后缀 + os.replace，防并发互相截断）"""
    from ..utils import atomic_write_json
    if not atomic_write_json(ALLOWLIST_FILE, data):
        logger.error("保存白名单失败: %s", ALLOWLIST_FILE)


def _prefix_match(pattern: str, hint: str) -> bool:
    """命令前缀匹配（词边界：放行 'git status' 不放行 'git statusx'）"""
    import re
    if not pattern:
        return False
    return re.match(r"^{}(\s|$)".format(re.escape(pattern)), hint) is not None


_SHELL_META_CHARS = set("&|;><()^`\n")


def _has_shell_meta(s: str) -> bool:
    """检查剩余命令段是否含 shell 链式/重定向元字符"""
    return any(c in _SHELL_META_CHARS for c in s)


def _is_allowlisted(name: str, arg_hint: str = "") -> bool:
    """判断工具调用是否命中白名单

    命令前缀命中后，剩余部分含 shell 元字符（& | ; > < 等）时**不放行**——
    防止 'git status && rm -rf /' 借 'git status' 白名单免确认执行。
    """
    data = _load_allowlist()
    hint = arg_hint.lower()
    # execute_command 只走命令前缀白名单——tools 列表里的同名条目不生效，
    # 防止空 hint 时把整个命令执行放行
    if name != "execute_command":
        tools = data.get("tools", [])
        if name in tools:
            return True
    commands = data.get("commands", [])
    for entry in commands:
        pattern = (entry.get("pattern") or "").lower()
        if _prefix_match(pattern, hint):
            return not _has_shell_meta(hint[len(pattern):])
    # 配置项 cmd_allowlist 同样作为命令前缀白名单生效
    if name == "execute_command":
        cfg_list = get_config("cmd_allowlist", []) or []
        for pat in cfg_list:
            pat = str(pat).lower()
            if _prefix_match(pat, hint):
                return not _has_shell_meta(hint[len(pat):])
    return False


def check_allowlist(name: str, arg_hint: str = "") -> bool:
    """对外查询白名单（供确认流程使用）"""
    return _is_allowlisted(name, arg_hint)


def allow_forever(name: str, arg_hint: str = "") -> str:
    """将工具/命令加入永久白名单（execute_command 要求非空命令前缀）"""
    if name == "execute_command":
        if not arg_hint or not arg_hint.strip():
            return "错误: 无法将空命令加入白名单"
        data = _load_allowlist()
        commands = data.setdefault("commands", [])
        if not any(c.get("pattern", "").lower() == arg_hint.lower() for c in commands):
            commands.append({"pattern": arg_hint})
        _save_allowlist(data)
        return f"已加入命令白名单: {arg_hint}"

    data = _load_allowlist()
    tools = data.setdefault("tools", [])
    if name not in tools:
        tools.append(name)
    _save_allowlist(data)
    return f"已加入工具白名单: {name}"


def remove_allowlist(name: str) -> None:
    """从白名单移除"""
    data = _load_allowlist()
    data["tools"] = [t for t in data.get("tools", []) if t != name]
    _save_allowlist(data)


# 导入并注册所有工具
from . import file_ops
from . import cmd_exec
from . import system
from . import todo_tools
from . import plan_tools
from . import memory_tools
from . import kb_tools
from . import subagent_tools
from . import skill_tools
