import threading
import time
from collections.abc import Callable


class SlidingWindowLimiter:
    """In-memory limiter. Good for a single instance; counters reset on restart."""

    def __init__(self, window_seconds: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def try_acquire(self, limits: dict[str, int]) -> int:
        """Count one attempt against every key.

        Returns 0 if allowed, otherwise the seconds to wait. Rejected attempts are not counted.
        """
        with self._lock:
            now = self._clock()
            self._prune(now)
            wait = 0.0
            for key, limit in limits.items():
                hits = self._hits.get(key, [])
                if len(hits) >= limit:
                    wait = max(wait, hits[-limit] + self._window - now)
            if wait > 0:
                return int(wait) + 1
            for key in limits:
                self._hits.setdefault(key, []).append(now)
            return 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def release(self, key: str) -> None:
        """Take back the latest attempt of a key."""
        with self._lock:
            if self._hits.get(key):
                self._hits[key].pop()

    def _prune(self, now: float) -> None:
        for key in list(self._hits):
            recent = [t for t in self._hits[key] if t > now - self._window]
            if recent:
                self._hits[key] = recent
            else:
                del self._hits[key]
