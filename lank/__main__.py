"""
lank - 私人 AI 终端助手
主入口模块
"""

import sys


def main():
    """主入口函数"""
    argv = sys.argv[1:]
    # web 学习中心仅依赖标准库：优先拦截，缺 rich/prompt_toolkit 也能启动
    if argv and argv[0] == "web":
        from .web_server import run_web_command
        raise SystemExit(run_web_command(argv[1:]))
    from .cli import cli
    raise SystemExit(cli())


if __name__ == "__main__":
    main()
