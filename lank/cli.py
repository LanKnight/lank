"""
CLI 命令处理模块
处理 lank tui / lank ai / lank set 等命令
"""

import json
import os
import sys
from typing import Any, Dict, List, Optional


from .config import run_set_command, load_config, get_config
from .logs import setup_logging
from .tui import run_tui
from .memory import save_conversation

# 初始化日志系统
setup_logging()

# Rich 导入
from rich.console import Console
from rich.panel import Panel
from rich.align import Align
from rich.box import DOUBLE


def print_help():
    """打印帮助信息"""
    from . import __version__
    print(f"""
╔══════════════════════════════════════════════════╗
║              LANK - 私人 AI 终端助手              ║
║                  v{__version__:<29}║
╚══════════════════════════════════════════════════╝

用法:
  lank tui             启动 TUI 聊天界面（支持 /ai 切换 AI 模式）
  lank ai [问题]       启动 AI 聊天界面（可带初始问题）
  lank run <任务>      非交互自动执行一整段任务（文件路径或文本，可选 --cwd DIR）
  lank runs [list]     查看最近的任务轨迹（trace）
  lank runs show <id>  回放指定任务的完整事件流（--json 输出原始事件）
  lank resume <id>     恢复被中止/中断的任务（--cwd DIR 指定工作目录）
  lank eval [suite]    运行评测集（任务集+断言，输出通过率/耗时/token 并与上次对比）
  lank memory explain <查询>  解释记忆检索打分与注入内容（--json / --full）
  lank mcp list        查看已配置的 MCP 服务器与发现的工具（--json）
  lank mcp tools [名称] 查看 MCP 工具注册名/描述/参数（--json）
  lank kb ingest <路径> 导入文件/目录到本地 RAG 知识库（--title/--id/--no-recursive）
  lank kb search <查询> 检索知识库并显示带引用片段（--top-k N / --json）
  lank kb list         查看知识库文档（--json）
  lank kb clear --yes  清空知识库
  lank skill list      查看本地技能索引（~/.lank/skills/<名称>/SKILL.md；--json）
  lank skill show <名称> 查看技能完整流程（--json）
  lank web [--port N]  启动交互式学习网页（概念卡/题库/轨迹回放/记忆解释/评测报告）
  lank set             交互式配置向导
  lank set show        查看当前配置
  lank set reset       重置配置
  lank set verify      验证配置是否正确
  lank set get <key>   获取配置项
  lank set set <k> <v> 设置配置项
  lank install         一键安装到系统（在任何目录下使用 lank）
  lank doctor          诊断环境问题
  lank help            显示此帮助

示例:
  lank tui             启动聊天界面
  lank ai              启动 AI 聊天界面
  lank ai 你好         启动 AI 聊天界面并打招呼
  lank ai 帮我读一下readme.md   AI 读取文件
  lank set             配置 API Key 等
  lank install         安装到系统 PATH
  lank doctor          检查环境配置

聊天命令:
  /ai /normal          切换 AI/普通模式 (TUI)
  /auto                切换自动模式（计划自动确认、审核自动通过）
  /test                切换测试模式（工具免确认，危险命令仍拦截）
  /clear               清空对话历史
  /save                保存对话
  /history             查看历史会话
  /resume <ID>         恢复历史会话（回滚到之前的聊天记录）
  /stats               显示使用统计
  /theme [名称]        显示/切换主题 (default/dark/cyberpunk/hacker/sunset)
  /model [名称]        显示/切换 AI 模型
  /export [json]       导出对话为 Markdown 或 JSON
  /todo list|add|done|del  管理待办事项
  /update              检查更新
  PageUp/PageDown      回看历史消息 (Ctrl+Home/Ctrl+End 跳顶/底)
  exit                 退出程序
""")



def render_ai_message(console: Console, role: str, content: str, ts: str = ""):
    """渲染一条 AI 聊天消息 — 简洁无边框"""
    from .utils import get_theme

    theme = get_theme()

    if role == "user":
        console.print(
            f"  [bold {theme['user_color']}]▸ 你:[/bold {theme['user_color']}] {content}"
        )
    elif role == "assistant":
        console.print(
            f"  [bold {theme['ai_color']}]▸ AI:[/bold {theme['ai_color']}] {content}"
        )
    elif role == "system":
        console.print(f"  [dim {theme['system_color']}]⚙ {content}[/dim {theme['system_color']}]")
    elif role == "tool":
        result_str = str(content)
        if len(result_str) > 300:
            result_str = result_str[:300] + "..."
        console.print(f"  [dim yellow]🔧 {result_str}[/dim yellow]")


def run_ai_chat(initial_question: Optional[str] = None):
    """运行 AI 聊天界面（全屏：输入框固定底部，内容上滚）

    复用 tui.ChatApp（ai_only 模式），所有交互在固定输入框完成。

    Args:
        initial_question: 初始问题（可选）
    """
    config = load_config()
    if not config.get("api_key"):
        print("❌ 未配置 API Key，请先执行: lank set")
        return 1

    try:
        from .ai_client import AIClient
    except ImportError:
        print("❌ 缺少 openai 库，请执行: pip install openai")
        return 1

    client = AIClient()
    ready, msg = client.is_ready()
    if not ready:
        print(f"❌ {msg}")
        return 1

    from .tui import run_ai_chat as _tui_ai_chat
    return _tui_ai_chat(initial_question, client=client)


def _run_headless(args) -> int:
    """lank run <任务文件/文本> [--cwd DIR]：非交互自动执行任务"""
    cwd = None
    task_parts = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--cwd":
            if i + 1 >= len(args):
                print("❌ --cwd 需要一个目录参数")
                return 2
            cwd = args[i + 1]
            i += 2
            continue
        task_parts.append(a)
        i += 1

    task_arg = " ".join(task_parts).strip()
    if not task_arg:
        print("用法: lank run <任务文件路径或文本> [--cwd DIR]")
        return 2

    from .runner import run_task
    return run_task(task_arg, cwd=cwd)


def run_install():
    """运行一键安装（将 lank 安装到系统 PATH）"""
    console = Console()
    
    title = Panel(
        Align.center("[bold cyan]🚀 LANK 一键安装[/bold cyan]"),
        border_style="bright_cyan",
        box=DOUBLE,
        padding=(1, 2),
    )
    console.print(title)
    console.print()
    
    # 检查 Python 环境
    console.print("[bold]🔍 检查 Python 环境...[/bold]")
    import sys as sys_module
    py_version = f"{sys_module.version_info.major}.{sys_module.version_info.minor}.{sys_module.version_info.micro}"
    console.print(f"  ✅ Python {py_version}")
    console.print()
    
    # 检查是否已安装
    try:
        from . import __version__
        console.print(f"[bold]📦 当前版本:[/bold] v{__version__}")
    except Exception:
        pass
    
    console.print("[bold]📦 正在安装 LANK 到系统...[/bold]")
    console.print("  [dim]执行: pip install --user -e .[/dim]")
    console.print()
    
    # 执行安装
    import subprocess
    import os
    
    # 获取当前项目目录
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--user", "-e", project_dir],
            capture_output=True,
            text=True,
            timeout=120,
        )
        
        if result.returncode == 0:
            console.print("[bold green]✅ 安装成功！[/bold green]")
            console.print()
            console.print("[bold]现在你可以在任何目录下使用 lank 命令了！[/bold]")
            console.print()
            console.print("  [bold yellow]⚠️ 重要：请重启终端后 lank 命令才能生效！[/bold yellow]")
            console.print()
            console.print("  用法示例（重启终端后）:")
            console.print("    lank tui         启动聊天界面")
            console.print("    lank ai          启动 AI 聊天")
            console.print("    lank set         配置向导")
            console.print("    lank doctor      诊断环境")
            console.print()
            console.print("  [dim]如果不想重启终端，也可以使用以下方式运行：[/dim]")
            console.print(f"    [dim]py -m lank [命令][/dim]")
            console.print()

            
            # 检查 lank 命令是否在 PATH 中，并尝试自动添加
            if sys.platform == "win32":
                user_base = os.path.join(os.path.expanduser("~"), "AppData", "Roaming", "Python")
                scripts_dirs = []
                if os.path.isdir(user_base):
                    for root, dirs, _ in os.walk(user_base):
                        for d in dirs:
                            scripts_dir = os.path.join(root, d, "Scripts")
                            if os.path.isdir(scripts_dir):
                                scripts_dirs.append(scripts_dir)
                        break
                
                if scripts_dirs:
                    scripts_dir = scripts_dirs[0]
                    # 检查是否已在用户 PATH 中（通过注册表）
                    try:
                        reg_result = subprocess.run(
                            ["reg", "query", "HKCU\\Environment", "/v", "PATH"],
                            capture_output=True, text=True, timeout=10,
                        )
                        user_path = ""
                        if reg_result.returncode == 0:
                            # 解析注册表输出
                            for line in reg_result.stdout.splitlines():
                                if "REG_SZ" in line or "REG_EXPAND_SZ" in line:
                                    parts = line.split("REG_SZ")
                                    if len(parts) > 1:
                                        user_path = parts[1].strip()
                                    elif len(line.split("REG_EXPAND_SZ")) > 1:
                                        user_path = line.split("REG_EXPAND_SZ")[1].strip()
                                    break
                        
                        if scripts_dir.lower() not in user_path.lower():
                            # 使用 reg add 追加到用户 PATH（避免 setx 的截断问题）
                   
                            if user_path:
                                new_path = f"{user_path};{scripts_dir}"
                            else:
                                new_path = scripts_dir
                            
                            result = subprocess.run(
                                ["reg", "add", "HKCU\\Environment", "/v", "PATH", "/t", "REG_EXPAND_SZ", "/d", new_path, "/f"],
                                capture_output=True, text=True, timeout=10,
                            )
                            if result.returncode == 0:
                                console.print("[bold green]✅ 已自动将 Scripts 目录添加到系统 PATH！[/bold green]")
                                console.print(f"   目录: {scripts_dir}")
                                console.print("[bold yellow]⚠️ 请重启终端后 lank 命令才能生效[/bold yellow]")
                            else:
                                raise Exception(result.stderr or "reg add failed")
                        else:
                            console.print("[bold green]✅ Scripts 目录已在 PATH 中[/bold green]")
                    except Exception as e:
                        console.print(f"[bold yellow]💡 提示:[/bold yellow] 请手动将以下目录添加到系统 PATH：")
                        console.print(f"    {scripts_dir}")
                        console.print(f"   方法: 系统属性 → 环境变量 → 用户变量 → PATH → 新建")
                    console.print()


        else:
            console.print("[bold red]❌ 安装失败！[/bold red]")
            console.print(f"  {result.stderr}")
            console.print()
            console.print("[bold]请尝试手动安装:[/bold]")
            console.print(f"  cd {project_dir}")
            console.print("  pip install --user -e .")
            console.print()
    except subprocess.TimeoutExpired:
        console.print("[bold red]❌ 安装超时，请检查网络连接后重试[/bold red]")
    except Exception as e:
        console.print(f"[bold red]❌ 安装出错: {e}[/bold red]")
    
    return 0


def run_doctor():
    """诊断环境问题"""
    console = Console()
    
    title = Panel(
        Align.center("[bold cyan]🔍 LANK 环境诊断[/bold cyan]"),
        border_style="bright_cyan",
        box=DOUBLE,
        padding=(1, 2),
    )
    console.print(title)
    console.print()
    
    issues = []
    
    # 1. 检查 Python 版本
    console.print("[bold]1. Python 环境[/bold]")
    py_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 8):
        console.print(f"  ✅ Python {py_version}")
    else:
        console.print(f"  ❌ Python {py_version}（需要 3.8+）")
        issues.append("Python 版本过低，请升级到 3.8+")
    console.print()
    
    # 2. 检查依赖
    console.print("[bold]2. 核心依赖[/bold]")
    deps = [
        ("rich", "rich"),
        ("prompt_toolkit", "prompt_toolkit"),
    ]
    all_deps_ok = True
    for name, import_name in deps:
        try:
            __import__(import_name)
            console.print(f"  ✅ {name}")
        except ImportError:
            console.print(f"  ❌ {name}（未安装）")
            all_deps_ok = False
            issues.append(f"缺少依赖: {name}，请执行: py -m pip install {name}")
    
    # 检查 openai（可选）
    try:
        import openai
        console.print(f"  ✅ openai (AI 功能可用)")
    except ImportError:
        console.print(f"  ⚠️ openai（未安装，AI 功能不可用）")
        console.print(f"     需要 AI 功能请执行: py -m pip install openai")
    console.print()
    
    # 3. 检查配置
    console.print("[bold]3. 配置检查[/bold]")
    config = load_config()
    
    # 检查 API Key 来源
    env_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if config.get("api_key"):
        _k = config["api_key"]
        # 短 Key 不拼前后缀（会外泄几乎全文）；长 Key 只露首4末2
        masked = f"{_k[:4]}****{_k[-2:]}" if len(_k) > 10 else "已设置（已隐去）"
        if env_key:
            console.print(f"  ✅ API Key 已配置: {masked} [dim](来自环境变量 OPENAI_API_KEY)[/dim]")
        else:
            console.print(f"  ✅ API Key 已配置: {masked} [dim](来自配置文件)[/dim]")
    else:
        console.print(f"  ❌ API Key 未配置")
        issues.append("API Key 未配置，请执行: lank set")
    
    if config.get("api_base"):
        base_source = ""
        env_base = os.environ.get("OPENAI_API_BASE", "").strip()
        if env_base:
            base_source = " [dim](来自环境变量 OPENAI_API_BASE)[/dim]"
        console.print(f"  ✅ API 地址: {config['api_base']}{base_source}")
    
    if config.get("model"):
        model_source = ""
        env_model = os.environ.get("OPENAI_MODEL", "").strip()
        if env_model:
            model_source = " [dim](来自环境变量 OPENAI_MODEL)[/dim]"
        console.print(f"  ✅ 模型: {config['model']}{model_source}")
    console.print()
    
    # 4. 检查安装方式
    console.print("[bold]4. 安装方式[/bold]")
    # 检查是否通过 pip install 安装
    try:
        from importlib.metadata import distribution, PackageNotFoundError
        try:
            dist = distribution("lank")
            console.print(f"  ✅ 已通过 pip 安装 (版本 {dist.version})")
            console.print(f"     安装路径: {dist.locate_file('') if hasattr(dist, 'locate_file') else 'Python site-packages'}")
        except PackageNotFoundError:
            console.print(f"  ⚠️ 未通过 pip 安装（使用开发模式）")
            console.print(f"     建议执行 'lank install' 安装到系统")
    except ImportError:
        # Python 3.7 及以下兼容
        console.print(f"  ⚠️ 无法检测安装方式")
    console.print()

    
    # 5. 检查 lank 命令是否在 PATH 中
    console.print("[bold]5. 命令可用性[/bold]")
    if sys.platform == "win32":
        import subprocess
        try:
            result = subprocess.run(["where", "lank"], capture_output=True, text=True)
            if result.returncode == 0:
                console.print(f"  ✅ lank 命令在 PATH 中: {result.stdout.strip()}")
            else:
                console.print(f"  ⚠️ lank 命令不在 PATH 中")
                console.print(f"     请执行 'lank install' 或手动添加 PATH")
        except Exception:
            console.print(f"  ⚠️ 无法检测 lank 命令")
    console.print()
    
    # 汇总
    console.print("[bold]📋 诊断结果[/bold]")
    if issues:
        console.print(f"  发现 [bold yellow]{len(issues)}[/bold yellow] 个问题：")
        for i, issue in enumerate(issues, 1):
            console.print(f"  {i}. {issue}")
        console.print()
        console.print("[bold]💡 建议:[/bold] 执行 'lank install' 完成安装，然后 'lank set' 配置 API Key")
    else:
        console.print("  ✅ 一切正常，可以愉快地使用 LANK 了！")
    console.print()
    
    return 0


def cli(argv: Optional[List[str]] = None) -> int:
    """主 CLI 入口"""
    if argv is None:
        argv = sys.argv[1:]

    if not argv or argv[0] in ("-h", "--help", "help"):
        print_help()
        return 0

    cmd = argv[0]

    # 需要调用工具的入口：先连接配置的 MCP 服务器并注册外部工具
    # （无配置时零开销；服务器失败只记录日志，不影响主流程）
    if cmd in ("tui", "ai", "run", "resume", "eval"):
        try:
            from .mcp_client import ensure_mcp_loaded
            ensure_mcp_loaded()
        except Exception:
            pass

    if cmd == "tui":
        return run_tui()

    elif cmd == "ai":
        initial_question = " ".join(argv[1:]) if len(argv) > 1 else None
        return run_ai_chat(initial_question)

    elif cmd == "run":
        return _run_headless(argv[1:])

    elif cmd == "runs":
        from .runs_cli import run_runs_command
        return run_runs_command(argv[1:])

    elif cmd == "resume":
        from .resume_cli import run_resume_command
        return run_resume_command(argv[1:])

    elif cmd == "eval":
        from .eval_cli import run_eval_command
        return run_eval_command(argv[1:])

    elif cmd == "memory":
        from .memory_cli import run_memory_command
        return run_memory_command(argv[1:])

    elif cmd == "mcp":
        from .mcp_cli import run_mcp_command
        return run_mcp_command(argv[1:])

    elif cmd == "kb":
        from .kb_cli import run_kb_command
        return run_kb_command(argv[1:])

    elif cmd == "skill":
        from .skill_cli import run_skill_command
        return run_skill_command(argv[1:])

    elif cmd == "web":
        from .web_server import run_web_command
        return run_web_command(argv[1:])

    elif cmd == "set":
        return run_set_command(argv[1:])

    elif cmd == "install":
        return run_install()

    elif cmd == "doctor":
        return run_doctor()

    elif cmd in ("version", "-v", "--version"):
        from . import __version__
        print(f"lank v{__version__}")
        return 0

    else:
        print(f"未知命令: {cmd}")
        print("使用 'lank help' 查看帮助")
        return 2

