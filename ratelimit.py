"""Tiny in-memory sliding-window rate limiter (resets when the server restarts)."""
import time
from collections import defaultdict, deque
_MAX_WINDOW = 3600
_hits: dict[str, deque] = defaultdict(deque)

def is_blocked(key: str, limit: int, window: int) -> bool:
    now = time.monotonic()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    return len(q) >= limit


def record(key: str) -> None:
    now = time.monotonic()
    _hits[key].append(now)
    if len(_hits) > 5000:   # keep memory bounded
        for k in [k for k, q in _hits.items() if not q or now - q[-1] > _MAX_WINDOW]:
            del _hits[k]


def reset() -> None:
    _hits.clear()
