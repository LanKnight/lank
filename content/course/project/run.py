"""项目入口：python run.py --demo 或 python run.py "你的任务"。"""

import sys

from minilank.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
