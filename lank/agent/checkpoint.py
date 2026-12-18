"""
agent/checkpoint.py - 任务状态持久化（断点恢复）

每次 run 在关键节点保存 `~/.lank/runs/<run_id>.state.json`（与 trace JSONL 同目录）：
  - plan 的完整快照（步骤状态、结果摘要、验收标准）
  - status：running / paused（预算超限等，可恢复）/ done / failed / abandoned / resumed
  - working_dir（恢复时默认回到原工作目录）
  - review_rounds_used（恢复时接着已完成的审核轮次继续）

可恢复判定：status ∈ {running, paused} 且 plan 含至少一个步骤。
恢复时生成新的 run_id 接续执行，旧 run 标记 status=resumed、resumed_by=<新 run_id>。
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

from ..logs import get_logger
from ..utils import atomic_write_json
from .trace import run_path

logger = get_logger("agent.checkpoint")

STATE_VERSION = 1
RESUMABLE_STATUSES = ("running", "paused")


def state_path(run_id: str) -> Path:
    """状态文件路径：与 trace 同目录的 <run_id>.state.json"""
    return run_path(run_id).with_suffix(".state.json")


def save_state(state: Dict[str, Any]) -> Optional[Path]:
    """原子写入任务状态（失败只记日志，不影响主流程）"""
    try:
        path = state_path(str(state.get("run_id") or ""))
    except ValueError as e:
        logger.warning("保存任务状态失败（非法 run_id）: %s", e)
        return None
    state.setdefault("version", STATE_VERSION)
    state.setdefault("updated_at", time.time())
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    ok = atomic_write_json(path, state)
    if not ok:
        logger.warning("保存任务状态失败: %s", path)
        return None
    return path


def load_state(run_id: str) -> Optional[Dict[str, Any]]:
    """读取任务状态；不存在或损坏返回 None"""
    try:
        path = state_path(run_id)
    except ValueError:
        return None
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        logger.warning("读取任务状态失败（%s）: %s", run_id, e)
        return None
    return data if isinstance(data, dict) else None


def is_resumable_state(state: Optional[Dict[str, Any]]) -> bool:
    """状态是否可恢复"""
    if not isinstance(state, dict):
        return False
    if str(state.get("status") or "") not in RESUMABLE_STATUSES:
        return False
    plan = state.get("plan")
    if not isinstance(plan, dict):
        return False
    steps = plan.get("steps")
    return isinstance(steps, list) and len(steps) > 0
