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
        self._last_sweep = time.time()

    def allow(self, key: str) -> bool:
        """Return True if `key` is within its quota, recording the hit."""
        now = time.time()
        with self._lock:
            cutoff = now - self.window
            # Once per window, drop keys with no hit inside it (else they live forever).
            if now - self._last_sweep > self.window:
                for k in [k for k, d in self._hits.items() if not d or d[-1] < cutoff]:
                    del self._hits[k]
                self._last_sweep = now
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.max_events:
                return False
            q.append(now)
            return True


# The chat path is the expensive one (multiple LLM calls per message).
chat_limiter = SlidingWindowLimiter(max_events=30, window_seconds=60.0)
# Keyed by client IP: account creation (each new account = a fresh chat quota)
# and voice transcription (a paid Groq call per request).
signup_limiter = SlidingWindowLimiter(max_events=20, window_seconds=3600.0)
transcribe_limiter = SlidingWindowLimiter(max_events=20, window_seconds=60.0)
# One reply is spoken as several <=200-char sentence chunks, so this is per chunk.
speak_limiter = SlidingWindowLimiter(max_events=90, window_seconds=60.0)
# Password guessing: keyed by "ip:username", so a stranger can't lock a member out of
# their account from elsewhere, and one network can't hammer one account.
login_limiter = SlidingWindowLimiter(max_events=10, window_seconds=900.0)
# The client IP can be spoofed (see client_ip), so one account also gets a cap across all
# addresses. Set well above the per-IP cap: a stranger can only lock a member out by
# hammering their name non-stop, and the member is back in 15 minutes after it stops.
login_account_limiter = SlidingWindowLimiter(max_events=30, window_seconds=900.0)


def client_ip(request) -> str:
    # Render runs uvicorn with proxy headers trusted, so request.client.host is already the
    # caller's address (verified live 2026-11-10: a plain request logs the real IP). It is the
    # leftmost X-Forwarded-For entry, so a determined client can spoof it to dodge a limit.
    # ponytail: accepted — keying on a proxy/edge entry instead risks one shared bucket for
    # every visitor, which would lock people out of /auth/anonymous (the crisis entry point).
    return request.client.host if request.client else "unknown"


if __name__ == "__main__":
    lim = SlidingWindowLimiter(max_events=2, window_seconds=0.05)
    assert lim.allow("a") and lim.allow("a") and not lim.allow("a")
    time.sleep(0.06)
    assert lim.allow("b")          # triggers a sweep: stale "a" is evicted
    assert "a" not in lim._hits and lim.allow("a")
    print("ratelimit ok")
