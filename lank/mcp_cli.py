"""
mcp_cli.py - `lank mcp list|tools` 命令（纯标准库）

用法：
  lank mcp list [--json]           查看已配置的 MCP 服务器及从 tools/list 发现的工具
  lank mcp tools [server] [--json] 查看 MCP 工具的注册名 / 描述 / 参数

命令结束后会关闭本次连接（不留下服务器子进程）。
"""

import json
import sys
from typing import Any, Dict, List, Optional

USAGE = """用法:
  lank mcp list [--json]             查看 MCP 服务器与工具发现结果
  lank mcp tools [server] [--json]   查看 MCP 工具详情（可按服务器名过滤）

配置（~/.lank/config.json）:
  "mcp_enabled": true,
  "mcp_servers": {
    "demo": {"command": "python", "args": ["server.py"], "cwd": "", "env": {}, "enabled": true}
  }
  "mcp_connect_timeout": 20,
  "mcp_call_timeout": 60
"""


def _parse_flags(args: List[str], with_server: bool = False):
    as_json = False
    server = None
    for a in args:
        if a == "--json":
            as_json = True
        elif a in ("-h", "--help"):
            return None, None, True
        elif not a.startswith("-") and with_server and server is None:
            server = a
        else:
            return None, None, False
    return as_json, server, False


def run_mcp_command(args: List[str]) -> int:
    """执行 `lank mcp ...`，返回退出码（0 成功 / 1 有错误 / 2 参数错误）"""
    from . import mcp_client

    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    sub = args[0]
    if sub == "list":
        as_json, _, want_help = _parse_flags(args[1:])
        if want_help:
            print(USAGE)
            return 0
        report = mcp_client.load_and_register(force=True)
        enabled = [r for r in report if r.get("enabled", True)]
        failed = [r for r in enabled if not r.get("ok")]
        try:
            if as_json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            elif not report:
                print("未配置 MCP 服务器（可在配置 mcp_servers 中添加；lank mcp --help 查看格式）")
            else:
                print(f"MCP 服务器（共 {len(report)} 个）:")
                for r in report:
                    name = r.get("name", "?")
                    if not r.get("enabled", True):
                        print(f"  ⏸  {name}  已禁用")
                    elif r.get("ok"):
                        tools = r.get("tools") or []
                        names = ", ".join(t.get("name", "") for t in tools) or "（无工具）"
                        ver = r.get("protocol_version") or "-"
                        print(f"  ✅ {name}  工具 {len(tools)} 个  protocol={ver}")
                        print(f"       {names}")
                    else:
                        print(f"  ❌ {name}  连接失败: {r.get('error', '')}")
        finally:
            mcp_client.reset_mcp()
        return 1 if failed else 0

    if sub == "tools":
        as_json, server, want_help = _parse_flags(args[1:], with_server=True)
        if want_help:
            print(USAGE)
            return 0
        try:
            report = mcp_client.load_and_register(force=True)
            entries = report
            if server:
                entries = [r for r in report if r.get("name") == server]
            failed = [r for r in entries if r.get("enabled", True) and not r.get("ok")]
            if as_json:
                print(json.dumps(entries, ensure_ascii=False, indent=2))
            elif server and not entries:
                print(f"错误: 未找到 MCP 服务器: {server}")
            else:
                shown = 0
                for r in entries:
                    if not r.get("enabled", True) or not r.get("ok"):
                        continue
                    for t in r.get("tools") or []:
                        shown += 1
                        params = t.get("parameters") or []
                        sig = ", ".join(
                            p.get("name", "") + ("" if p.get("required", True) else "?")
                            for p in params
                        )
                        print(f"[{r.get('name')}] {t.get('name')}  ← {t.get('mcp_name')}")
                        print(f"  描述: {t.get('description') or '（无）'}")
                        flags = []
                        if t.get("readonly"):
                            flags.append("只读")
                        if t.get("idempotent"):
                            flags.append("幂等")
                        if t.get("retryable"):
                            flags.append("可重试")
                        if t.get("destructive"):
                            flags.append("破坏性")
                        flag_text = f"{'/'.join(flags)}; " if flags else ""
                        print(f"  参数: {sig or '（无）'}  （{flag_text}默认需确认；外部内容按不可信标记）")
                for r in entries:
                    if r.get("enabled", True) and not r.get("ok"):
                        print(f"❌ {r.get('name')}: {r.get('error', '')}")
                if not shown and not failed:
                    print("没有可用的 MCP 工具")
        finally:
            mcp_client.reset_mcp()
        if server and not entries:
            return 1
        return 1 if failed else 0

    print(f"未知 mcp 子命令: {sub}\n{USAGE}")
    return 2
