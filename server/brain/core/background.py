"""Fire-and-forget task helper.

`asyncio.create_task` only weak-references the task, so a discarded handle can be
garbage-collected mid-flight. Everything we detach from a request (memory writes,
profile refresh, audit rows, the retrieval warmup) routes through here so it is
held until it finishes — and so a failure gets logged instead of surfacing as a
bare "exception was never retrieved".
"""

import asyncio
from typing import Set

_TASKS: Set[asyncio.Task] = set()


def spawn(coro, label: str = "background") -> asyncio.Task:
    """Run `coro` detached from the caller, keeping a strong reference to it."""
    task = asyncio.ensure_future(coro)
    _TASKS.add(task)

    def _done(t: asyncio.Task) -> None:
        _TASKS.discard(t)
        if not t.cancelled() and t.exception() is not None:
            print(f"⚠ {label} task failed: {t.exception()}")

    task.add_done_callback(_done)
    return task
