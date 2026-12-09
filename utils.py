import re
import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """Sliding-window limiter, per process (fine for a single-container portfolio)."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window = limit, window_seconds
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


def client_ip(request) -> str:
    return request.client.host if request.client else "unknown"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:100] or "item"


class TTLCache:
    def __init__(self, ttl: int):
        self.ttl, self._data = ttl, {}

    def get(self, key, loader):
        hit = self._data.get(key)
        if hit and time.monotonic() - hit[0] < self.ttl:
            return hit[1]
        value = loader()
        self._data[key] = (time.monotonic(), value)
        return value

    def clear(self):
        self._data.clear()
