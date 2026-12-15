"""The count of harvested examples over time, for the Training page's chart.

Most harvested rows carry no time of their own, so the studio records the count as it
goes: a point when the count changes (at most once a minute), and one every 10 minutes
even when nothing changes, so a stalled harvester shows as a flat line instead of
going unnoticed (Dec 12: no new example for hours while the page said "Collecting").
"""
import json
import os
import threading
import time
from typing import Any, Dict, List, Optional

CHANGE_GAP_SECONDS = 60
STEADY_GAP_SECONDS = 600
MAX_POINTS = 2000  # about two weeks at one point every 10 minutes


def _load(path: str) -> List[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            pts = json.load(f).get("points") or []
        return [p for p in pts if isinstance(p, dict) and {"t", "rows", "usable"} <= set(p)]
    except (OSError, ValueError, AttributeError):
        return []


def record(
    path: str,
    total: int,
    usable: int,
    now: Optional[float] = None,
    max_points: int = MAX_POINTS,
) -> List[Dict[str, Any]]:
    """Adds a point when it is due and returns the history, oldest first."""
    now = int(time.time() if now is None else now)
    points = _load(path)
    last = points[-1] if points else None
    due = (
        last is None
        or (int(total) != last["rows"] and now - last["t"] >= CHANGE_GAP_SECONDS)
        or now - last["t"] >= STEADY_GAP_SECONDS
    )
    if not due:
        return points
    points.append({"t": now, "rows": int(total), "usable": int(usable)})
    points = points[-max_points:]
    from backend.engine.failsafe import replace_with_retry
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"  # two tabs can poll at once
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"points": points}, f)
        replace_with_retry(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return points
