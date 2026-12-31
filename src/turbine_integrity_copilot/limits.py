"""Per-client rate limits, held in memory.

The counts are lost on restart and are not shared between instances: a deployment with more
than one instance needs a shared store. The vision and tool values were set by the project owner
(ADR-033). The web API values are proposed and not yet confirmed.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MINUTE, DAY = 60.0, 86_400.0
INSPECTIONS_PER_MINUTE = 10
INSPECTIONS_PER_DAY = 100
INSPECTIONS_PER_DAY_ALL_CLIENTS = 500
TOOL_CALLS_PER_MINUTE = 60
API_ASKS_PER_MINUTE = 20
API_ASKS_PER_DAY = 200
API_ASKS_PER_DAY_ALL_CLIENTS = 500
API_CALLS_PER_MINUTE = 60


class RateLimiter:
    """Sliding windows. A refused request is not counted."""

    def __init__(
        self,
        per_minute: int,
        per_day: int | None = None,
        total_per_day: int | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._per_minute, self._per_day, self._total = per_minute, per_day, total_per_day
        self._clock = clock
        self._keep = DAY if per_day else MINUTE
        self._clients: dict[str, deque[float]] = {}
        self._all: deque[float] = deque()
        self._lock = Lock()

    def allow(self, client: str) -> bool:
        with self._lock:
            now = self._clock()
            seen = self._clients.setdefault(client, deque())
            while seen and now - seen[0] >= self._keep:
                seen.popleft()
            while self._all and now - self._all[0] >= DAY:
                self._all.popleft()
            over = (
                sum(now - at < MINUTE for at in seen) >= self._per_minute
                or (self._per_day is not None and len(seen) >= self._per_day)
                or (self._total is not None and len(self._all) >= self._total)
            )
            if over:
                return False
            seen.append(now)
            if self._total is not None:
                self._all.append(now)
            return True


def inspection_limiter() -> RateLimiter:
    return RateLimiter(INSPECTIONS_PER_MINUTE, INSPECTIONS_PER_DAY, INSPECTIONS_PER_DAY_ALL_CLIENTS)


def api_ask_limiter() -> RateLimiter:
    return RateLimiter(API_ASKS_PER_MINUTE, API_ASKS_PER_DAY, API_ASKS_PER_DAY_ALL_CLIENTS)
