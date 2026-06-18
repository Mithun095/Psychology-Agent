"""
Lightweight in-process rate limiter.

A sliding-window counter keyed by identity (user id). Good enough to stop runaway
loops / abuse on the expensive LLM chat path for a single-instance demo. For a
multi-instance deployment, swap the backing store for Redis.
"""

import time
import threading
from collections import defaultdict, deque
from typing import Deque, Dict


class SlidingWindowLimiter:
    def __init__(self, max_events: int, window_seconds: float):
        self.max_events = max_events
        self.window = window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Return True if `key` is within its quota, recording the hit."""
        now = time.time()
        with self._lock:
            q = self._hits[key]
            cutoff = now - self.window
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True


# The chat path is the expensive one (multiple LLM calls per message).
chat_limiter = SlidingWindowLimiter(max_events=30, window_seconds=60.0)
