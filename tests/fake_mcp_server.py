"""测试用最小 MCP stdio 服务器（JSON-RPC 2.0，按行分隔）

用于离线验证 lank/mcp_client.py：
  - initialize / notifications/initialized 握手
  - tools/list 分页（page2 用 nextCursor）
  - tools/call：echo / add / fail（isError=true）/ 未知工具错误
"""

import json
import sys


def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error(rid, code, message):
    _send({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})


def _handle(msg):
    method = msg.get("method")
    rid = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        _send({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "fake-mcp", "version": "0.1.0"},
            },
        })
        return

    if method == "notifications/initialized":
        return  # 通知无需响应

    if method == "tools/list":
        cursor = params.get("cursor")
        if cursor == "page2":
            _send({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "tools": [
                        {
                            "name": "fail",
                            "description": "总是返回错误（测试 isError）",
                            "inputSchema": {"type": "object", "properties": {}},
                        }
                    ]
                },
            })
        else:
            _send({
                "jsonrpc": "2.0",
                "id": rid,
                "result": {
                    "tools": [
                        {
                            "name": "echo",
                            "description": "回显文本",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "message": {"type": "string", "description": "要回显的文本"},
                                },
                                "required": ["message"],
                            },
                            "annotations": {"readOnlyHint": True, "idempotentHint": True},
                        },
                        {
                            "name": "add",
                            "description": "两数相加",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "a": {"type": "number", "description": "第一个加数"},
                                    "b": {"type": "number", "description": "第二个加数"},
                                },
                                "required": ["a", "b"],
                            },
                        },
                    ],
                    "nextCursor": "page2",
                },
            })
        return

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "echo":
            text = "echo:" + str(args.get("message", ""))
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": text}], "isError": False}})
        elif name == "add":
            try:
                total = float(args.get("a")) + float(args.get("b"))
                if total == int(total):
                    total = int(total)
            except (TypeError, ValueError):
                _send({"jsonrpc": "2.0", "id": rid, "result": {
                    "content": [{"type": "text", "text": "参数错误"}], "isError": True}})
                return
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": str(total)}], "isError": False}})
        elif name == "fail":
            _send({"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": "工具失败原因"}], "isError": True}})
        else:
            _error(rid, -32602, f"Unknown tool: {name}")
        return

    if method == "ping":
        _send({"jsonrpc": "2.0", "id": rid, "result": {}})
        return

    if rid is not None:
        _error(rid, -32601, f"Method not found: {method}")


def main():
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(msg, dict):
            _handle(msg)


if __name__ == "__main__":
    main()
