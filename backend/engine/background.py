"""
Background task helper.

`asyncio.create_task()` only keeps a weak reference to the task it returns, so a
fire-and-forget task can be garbage-collected before it finishes. `spawn()` keeps
a strong reference until the task is done and logs any crash instead of losing it.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Coroutine, Optional, Set

logger = logging.getLogger("engine.background")

_BACKGROUND_TASKS: Set["asyncio.Task[Any]"] = set()


def _on_done(task: "asyncio.Task[Any]") -> None:
    _BACKGROUND_TASKS.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error(f"[background] Task {task.get_name()} crashed: {exc!r}", exc_info=exc)


def spawn(coro: Coroutine[Any, Any, Any], name: Optional[str] = None) -> "asyncio.Task[Any]":
    """Starts `coro` in the background and keeps it alive until it finishes."""
    task = asyncio.create_task(coro, name=name)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_on_done)
    return task


def active_task_count() -> int:
    return len(_BACKGROUND_TASKS)
