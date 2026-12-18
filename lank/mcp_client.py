"""
mcp_client.py - 最小可用 MCP（Model Context Protocol）客户端（stdio 传输，纯标准库）

MCP 把外部工具/资源/提示词标准化为协议：
  Host（本应用）→ 每个 Server 一个 Client 会话 → Server（外部进程）

本模块实现（learning-roadmap 阶段 D / gap-analysis P1-5）：
  - MCPSession：拉起 stdio 服务器子进程，按行分隔的 JSON-RPC 2.0 通信：
      initialize → notifications/initialized → tools/list → tools/call
    每个请求有超时；服务器输出的非协议噪声跳过；读取线程 + 队列避免阻塞。
  - 加载配置 `mcp_servers` 中启用的服务器，把 `tools/list` 返回的工具注册进
    lank 工具表：命名 `mcp__<server>__<tool>`，category="mcp"，
    默认需确认（approval="confirm"），输出按不可信外部内容处理。
  - 单个服务器连接/调用失败只记录到报告，不影响主流程。
  - MCP 工具只在 ACT 阶段可用（toolset 按注册表动态纳入，PLAN/REVIEW 仍只给控制工具）。

配置示例（~/.lank/config.json）：
  "mcp_servers": {
    "demo": {
      "command": "python",
      "args": ["path/to/server.py"],
      "cwd": "",            // 可选
      "env": {},            // 可选（叠加在继承环境上）
      "enabled": true       // 可选，false 则跳过
    }
  }
  "mcp_enabled": true,          // 全局开关
  "mcp_connect_timeout": 20,    // 握手 / tools/list 超时（秒）
  "mcp_call_timeout": 60        // tools/call 超时（秒）
"""

import hashlib
import json
import os
import queue
import re
import subprocess
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .config import get_config
from .logs import get_logger

logger = get_logger("mcp")

MCP_PROTOCOL_VERSION = "2025-03-26"
_TOOL_NAME_MAX = 64
_SAFE_SEG_RE = re.compile(r"[^A-Za-z0-9_-]")
_EOF = object()


class MCPError(Exception):
    """MCP 协议/连接层错误"""


class MCPTimeoutError(MCPError):
    """MCP 请求超时"""


class MCPToolError(MCPError):
    """MCP 工具返回 isError=true（业务错误）"""


def _safe_segment(value: str) -> str:
    return _SAFE_SEG_RE.sub("_", str(value or "")) or "x"


def mcp_tool_name(server: str, tool: str) -> str:
    """生成合法（OpenAI function name）且不超长的注册工具名"""
    name = f"mcp__{_safe_segment(server)}__{_safe_segment(tool)}"
    if len(name) > _TOOL_NAME_MAX:
        digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
        name = name[: _TOOL_NAME_MAX - 9] + "_" + digest
    return name


def schema_to_parameters(schema: Any) -> List[Dict[str, Any]]:
    """把 MCP inputSchema（JSON Schema object）转成 lank 工具参数定义列表"""
    if not isinstance(schema, dict):
        return []
    props = schema.get("properties")
    if not isinstance(props, dict):
        return []
    required = set(schema.get("required") or []) if isinstance(schema.get("required"), (list, tuple)) else set()
    allowed_types = {"string", "integer", "number", "boolean", "array", "object"}
    params: List[Dict[str, Any]] = []
    for pname, pschema in props.items():
        if not isinstance(pschema, dict):
            pschema = {}
        ptype = pschema.get("type", "string")
        if isinstance(ptype, list):
            non_null = [t for t in ptype if t != "null"]
            ptype = non_null[0] if non_null else "string"
        if ptype not in allowed_types:
            ptype = "string"
        desc = str(pschema.get("description") or "")
        enum = pschema.get("enum")
        if isinstance(enum, list) and enum:
            desc += f"（可选值: {', '.join(str(v) for v in enum)}）"
        params.append({
            "name": str(pname),
            "type": ptype,
            "description": desc,
            "required": pname in required,
        })
    return params


def _extract_tool_result(result: Dict[str, Any]) -> str:
    """把 tools/call 的 result 转成喂给模型的文本（text / resource / structuredContent）"""
    parts: List[str] = []
    content = result.get("content")
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                parts.append(str(block))
                continue
            btype = block.get("type")
            if btype == "text":
                parts.append(str(block.get("text", "")))
            elif btype in ("image", "audio"):
                parts.append(f"[{btype}: {block.get('mimeType', '')}]")
            elif btype == "resource":
                res = block.get("resource")
                if isinstance(res, dict):
                    txt = res.get("text")
                    parts.append(str(txt) if txt is not None else f"[resource: {res.get('uri', '')}]")
                else:
                    parts.append(str(res))
            else:
                parts.append(json.dumps(block, ensure_ascii=False, default=str))
    if parts:
        return "\n".join(parts)
    structured = result.get("structuredContent")
    if structured is not None:
        return json.dumps(structured, ensure_ascii=False, default=str)
    value = result.get("value")
    if isinstance(value, str):
        return value
    return ""


class MCPSession:
    """一个 MCP Server 的 stdio 会话（JSON-RPC 2.0，按行分隔）"""

    def __init__(self, name: str, command: str, args: Optional[List[str]] = None,
                 cwd: Optional[str] = None, env: Optional[Dict[str, str]] = None,
                 connect_timeout: float = 20, call_timeout: float = 60):
        self.name = str(name)
        self.command = str(command)
        self.args = [str(a) for a in (args or [])]
        self.cwd = cwd or None
        self.env = env or {}
        self.connect_timeout = float(connect_timeout or 20)
        self.call_timeout = float(call_timeout or 60)
        self._proc: Optional[subprocess.Popen] = None
        self._stdin = None
        self._stdout = None
        self._reader: Optional[threading.Thread] = None
        self._queue: "queue.Queue[Any]" = queue.Queue()
        self._lock = threading.Lock()
        self._next_id = 0
        self.server_info: Dict[str, Any] = {}
        self.capabilities: Dict[str, Any] = {}
        self.protocol_version = ""
        self.tools: List[Dict[str, Any]] = []

    # ── 生命周期 ──

    def start(self) -> "MCPSession":
        """启动子进程并完成 MCP 握手（initialize + initialized 通知）"""
        if self._proc is not None:
            return self
        env = dict(os.environ)
        env.update({str(k): str(v) for k, v in self.env.items()})
        cmd = [self.command] + self.args
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,  # 防服务器日志打花 TUI / 管道阻塞
                cwd=self.cwd,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except Exception as e:
            raise MCPError(f"启动 MCP 服务器 {self.name} 失败: {e}") from e
        self._stdin = self._proc.stdin
        self._stdout = self._proc.stdout
        self._reader = threading.Thread(
            target=self._read_loop, name=f"mcp-{self.name}", daemon=True,
        )
        self._reader.start()
        try:
            from . import __version__
            result = self._request("initialize", {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "lank", "version": __version__},
            }, timeout=self.connect_timeout)
            self.protocol_version = str(result.get("protocolVersion") or "")
            self.capabilities = result.get("capabilities") or {}
            info = result.get("serverInfo")
            self.server_info = info if isinstance(info, dict) else {}
            self._notify("notifications/initialized", {})
            return self
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """关闭 stdin、终止子进程并回收读取线程（幂等）"""
        proc = self._proc
        stdin = self._stdin
        stdout = self._stdout
        reader = self._reader
        self._proc = None
        self._stdin = None
        self._stdout = None
        try:
            if stdin is not None:
                stdin.close()
        except Exception:
            pass
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except Exception:
                    pass
        if reader is not None and reader.is_alive() and reader is not threading.current_thread():
            reader.join(timeout=1.0)
        try:
            if stdout is not None:
                stdout.close()
        except Exception:
            pass

    def __enter__(self) -> "MCPSession":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ── 底层通信 ──

    def _read_loop(self) -> None:
        stdout = self._stdout
        try:
            while True:
                line = stdout.readline()  # type: ignore[union-attr]
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    logger.debug("MCP %s 非 JSON 输出已跳过: %.120s", self.name, line)
                    continue
                if isinstance(msg, dict):
                    self._queue.put(msg)
        except Exception as e:
            logger.debug("MCP %s 读取线程结束: %s", self.name, e)
        finally:
            self._queue.put(_EOF)

    def _send(self, payload: Dict[str, Any]) -> None:
        if self._stdin is None or self._proc is None or self._proc.poll() is not None:
            raise MCPError(f"MCP 服务器 {self.name} 未运行")
        try:
            self._stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._stdin.flush()
        except (OSError, ValueError) as e:
            raise MCPError(f"向 MCP 服务器 {self.name} 发送消息失败: {e}") from e

    def _notify(self, method: str, params: Optional[Dict[str, Any]] = None) -> None:
        payload: Dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        self._send(payload)

    def _request(self, method: str, params: Optional[Dict[str, Any]] = None,
                 timeout: Optional[float] = None) -> Dict[str, Any]:
        wait_s = float(timeout if timeout is not None else self.call_timeout)
        with self._lock:
            self._next_id += 1
            rid = self._next_id
            payload: Dict[str, Any] = {"jsonrpc": "2.0", "id": rid, "method": method}
            if params is not None:
                payload["params"] = params
            self._send(payload)
            deadline = time.time() + wait_s
            while True:
                remaining = deadline - time.time()
                if remaining <= 0:
                    raise MCPTimeoutError(
                        f"MCP 请求超时: {method}（{wait_s:g}s，服务器 {self.name}）"
                    )
                try:
                    msg = self._queue.get(timeout=remaining)
                except queue.Empty:
                    raise MCPTimeoutError(
                        f"MCP 请求超时: {method}（{wait_s:g}s，服务器 {self.name}）"
                    )
                if msg is _EOF:
                    self._queue.put(_EOF)
                    raise MCPError(f"MCP 服务器 {self.name} 已退出（{method}）")
                if not isinstance(msg, dict):
                    continue
                if "method" in msg:
                    # 服务器发来的请求：简单拒绝未知方法，避免服务器一直等响应
                    if "id" in msg:
                        try:
                            self._send({
                                "jsonrpc": "2.0", "id": msg.get("id"),
                                "error": {"code": -32601, "message": "Method not found"},
                            })
                        except MCPError:
                            pass
                    continue
                if msg.get("id") != rid:
                    continue
                err = msg.get("error")
                if err:
                    if isinstance(err, dict):
                        raise MCPError(
                            f"MCP 错误 {err.get('code')}: {err.get('message')}（method={method}）"
                        )
                    raise MCPError(f"MCP 错误: {err}（method={method}）")
                result = msg.get("result")
                return result if isinstance(result, dict) else {"value": result}

    # ── 协议方法 ──

    def list_tools(self) -> List[Dict[str, Any]]:
        """tools/list（自动跟随 nextCursor 分页）"""
        tools: List[Dict[str, Any]] = []
        cursor: Optional[str] = None
        for _ in range(100):
            params: Dict[str, Any] = {"cursor": cursor} if cursor else {}
            result = self._request("tools/list", params, timeout=self.connect_timeout)
            batch = result.get("tools") or []
            if isinstance(batch, list):
                tools.extend(t for t in batch if isinstance(t, dict))
            next_cursor = result.get("nextCursor")
            if not next_cursor or not isinstance(next_cursor, str):
                break
            cursor = next_cursor
        self.tools = tools
        return tools

    def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> str:
        """tools/call → 文本结果；isError 抛 MCPToolError"""
        result = self._request(
            "tools/call",
            {"name": str(tool_name), "arguments": dict(arguments or {})},
            timeout=self.call_timeout,
        )
        text = _extract_tool_result(result)
        if result.get("isError"):
            raise MCPToolError(text or f"MCP 工具 {tool_name} 返回错误")
        return text


# ── 注册表接入 ──

_sessions: Dict[str, MCPSession] = {}
_registered_names: List[str] = []
_report: List[Dict[str, Any]] = []
_loaded = False
_loaded_lock = threading.Lock()


def get_server_specs(servers_cfg: Any = None) -> List[Dict[str, Any]]:
    """解析 mcp_servers 配置为统一列表

    支持两种写法：
      - 字典（推荐）：{"demo": {"command": "...", "args": [...], ...}}
      - 列表：[{"name": "demo", "command": "...", "args": [...]}, ...]
    """
    if servers_cfg is None:
        try:
            servers_cfg = get_config("mcp_servers", {}) or {}
        except Exception:
            servers_cfg = {}
    entries: List[Dict[str, Any]] = []
    if isinstance(servers_cfg, dict):
        for name, spec in servers_cfg.items():
            if isinstance(spec, dict):
                item = dict(spec)
                item["name"] = str(name)
                entries.append(item)
    elif isinstance(servers_cfg, list):
        for spec in servers_cfg:
            if isinstance(spec, dict) and spec.get("name"):
                entries.append(dict(spec))
    return entries


def _register_mcp_tool(server_name: str, tool: Dict[str, Any],
                       session: MCPSession) -> Dict[str, Any]:
    """把一个 MCP 工具注册进 lank 工具表，返回注册详情"""
    from .tools import get_tool, register_tool, unregister_tool

    original = str(tool.get("name") or "").strip()
    base = mcp_tool_name(server_name, original)
    name = base
    existing = get_tool(name)
    if existing is not None:
        meta = existing.get("metadata") or {}
        if meta.get("mcp_server") == server_name and meta.get("mcp_tool") == original:
            unregister_tool(name)
            if name in _registered_names:
                _registered_names.remove(name)
        else:
            digest = hashlib.sha1(f"{server_name}:{original}".encode("utf-8")).hexdigest()[:6]
            name = base[: _TOOL_NAME_MAX - 7] + "_" + digest

    params = schema_to_parameters(tool.get("inputSchema"))
    desc = str(tool.get("description") or "").strip() or f"MCP 工具 {original}"
    full_desc = f"[MCP:{server_name}] {desc}"
    annotations = tool.get("annotations")
    if not isinstance(annotations, dict):
        annotations = {}
    readonly = bool(annotations.get("readOnlyHint", False))
    idempotent = bool(annotations.get("idempotentHint", readonly))
    destructive = bool(annotations.get("destructiveHint", False))
    retryable = bool(readonly or idempotent)  # 只读/幂等外部工具才允许自动重试

    def _proxy(**kwargs):
        from .tools.errors import ToolError
        try:
            return session.call_tool(original, kwargs)
        except MCPTimeoutError as e:
            raise ToolError(
                f"MCP 调用超时 {server_name}/{original}: {e}",
                code="timeout",
                hint="检查 mcp_call_timeout 或 MCP 服务器状态",
                retryable=True,
            ) from e
        except MCPToolError as e:
            raise ToolError(
                f"MCP 工具 {server_name}/{original} 返回错误: {e}",
                code="mcp_tool_error",
                hint="MCP 工具返回 isError=true（业务错误，不自动重试）",
                retryable=False,
            ) from e
        except MCPError as e:
            raise ToolError(
                f"MCP 调用失败 {server_name}/{original}: {e}",
                code="mcp_error",
                hint="检查 MCP 服务器进程与连接",
                retryable=True,
            ) from e

    register_tool(
        name=name,
        description=full_desc,
        func=_proxy,
        parameters=params,
        category="mcp",
        danger_level=2 if destructive else 1,
        approval="confirm",       # 外部工具默认需要用户确认（白名单可免）
        untrusted_output=True,    # 外部内容按不可信数据处理
        metadata={"mcp_server": server_name, "mcp_tool": original},
        readonly=readonly,
        idempotent=idempotent,
        retryable=retryable,
    )
    _registered_names.append(name)
    return {
        "name": name,
        "mcp_name": original,
        "description": desc,
        "parameters": params,
        "readonly": readonly,
        "idempotent": idempotent,
        "retryable": retryable,
        "destructive": destructive,
    }


def reset_mcp() -> None:
    """关闭全部 MCP 会话并注销其注册的工具（测试 / 重载用）"""
    global _loaded
    for session in list(_sessions.values()):
        try:
            session.close()
        except Exception:
            pass
    _sessions.clear()
    try:
        from .tools import unregister_tool
        for name in list(_registered_names):
            unregister_tool(name)
    except Exception:
        pass
    _registered_names.clear()
    _report.clear()
    _loaded = False


def load_and_register(servers: Any = None, force: bool = False) -> List[Dict[str, Any]]:
    """连接 mcp_servers 配置中的服务器并注册发现的工具

    Args:
        servers: 直接传入服务器配置（测试用）；None 时读配置 mcp_servers
        force:   True 忽略已加载缓存，关闭旧会话后重新加载

    Returns:
        每个服务器的报告列表：
          {name, ok, tools:[{name,mcp_name,description,parameters}],
           error, server_info, protocol_version, enabled}
    """
    global _loaded, _report
    with _loaded_lock:
        if _loaded and not force and servers is None:
            return list(_report)
        reset_mcp()  # 内部会把 _loaded 置 False
        if not bool(get_config("mcp_enabled", True)):
            _loaded = True
            _report = []
            return []
        try:
            connect_timeout = float(get_config("mcp_connect_timeout", 20) or 20)
        except (TypeError, ValueError):
            connect_timeout = 20.0
        try:
            call_timeout = float(get_config("mcp_call_timeout", 60) or 60)
        except (TypeError, ValueError):
            call_timeout = 60.0

        report: List[Dict[str, Any]] = []
        for entry in get_server_specs(servers):
            server_name = str(entry.get("name") or "").strip()
            if not server_name:
                continue
            if entry.get("enabled", True) is False:
                report.append({
                    "name": server_name, "ok": True, "enabled": False,
                    "tools": [], "error": "已禁用",
                    "server_info": {}, "protocol_version": "",
                })
                continue
            command = str(entry.get("command") or "").strip()
            if not command:
                report.append({
                    "name": server_name, "ok": False, "enabled": True,
                    "tools": [], "error": "缺少 command 配置",
                    "server_info": {}, "protocol_version": "",
                })
                continue
            args = entry.get("args") or []
            if isinstance(args, str):
                args = [args]
            env_cfg = entry.get("env")
            if not isinstance(env_cfg, dict):
                env_cfg = {}
            session = MCPSession(
                name=server_name,
                command=command,
                args=list(args),
                cwd=entry.get("cwd") or None,
                env=env_cfg,
                connect_timeout=connect_timeout,
                call_timeout=call_timeout,
            )
            try:
                session.start()
                raw_tools = session.list_tools()
                registered: List[Dict[str, Any]] = []
                for tool in raw_tools:
                    if not str(tool.get("name") or "").strip():
                        continue
                    registered.append(_register_mcp_tool(server_name, tool, session))
                _sessions[server_name] = session
                report.append({
                    "name": server_name,
                    "ok": True,
                    "enabled": True,
                    "tools": registered,
                    "error": "",
                    "server_info": session.server_info,
                    "protocol_version": session.protocol_version,
                })
                logger.info("MCP 服务器 %s 已连接，注册 %d 个工具", server_name, len(registered))
            except Exception as e:
                logger.warning("MCP 服务器 %s 加载失败: %s", server_name, e)
                try:
                    session.close()
                except Exception:
                    pass
                report.append({
                    "name": server_name,
                    "ok": False,
                    "enabled": True,
                    "tools": [],
                    "error": str(e),
                    "server_info": {},
                    "protocol_version": "",
                })
        _report = report
        _loaded = True
        return list(report)


def ensure_mcp_loaded() -> List[Dict[str, Any]]:
    """供 CLI / runner 调用的安全入口：任何异常都不影响主流程"""
    try:
        return load_and_register()
    except Exception as e:
        logger.warning("加载 MCP 工具失败（不影响主流程）: %s", e)
        return []
