"""Stop calling a model step that keeps failing, and try it again after a pause (ADR-041).

Only the model steps with something to fall back to are guarded. State is held in this process.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from turbine_integrity_copilot import observability

GUARDED = frozenset({"supervisor", "retrieval", "drafter", "verifier"})
# Steps that normally take about a second are given less, so less counts as a fair time.
FAIR_TIME = {"supervisor": 10.0, "retrieval": 10.0}
ALWAYS_COUNTS = frozenset({"429", "500", "502", "503", "transport"})
# These can also come from our own short deadline, so they count only if the call had a fair time.
COUNTS_IF_GIVEN_TIME = frozenset({"504", "timeout"})


class BreakerOpen(RuntimeError):
    """The call was not made, because this step has been failing."""


class CircuitBreaker:
    def __init__(
        self,
        *,
        threshold: int = 3,
        pause: float = 30.0,
        fair_time: float = 20.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.threshold, self.pause, self.fair_time, self._clock = threshold, pause, fair_time, clock
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}
        self._probing: set[str] = set()

    def check(self, role: str) -> None:
        """Raise BreakerOpen, or let the call through. After the pause, one call tries the step."""
        if role not in GUARDED:
            return
        with self._lock:
            until = self._open_until.get(role)
            if until is None:
                return
            if self._clock() < until or role in self._probing:
                observability.event("breaker", role=role, state="skipped")
                raise BreakerOpen(role)
            self._probing.add(role)
        observability.event("breaker", role=role, state="trying")

    def record(self, role: str, status: str | None, given: float | None = None) -> None:
        """The outcome of a call that was let through. `status` is None if it succeeded."""
        if role not in GUARDED:
            return
        counts = status in ALWAYS_COUNTS or (
            status in COUNTS_IF_GIVEN_TIME
            and (given is None or given >= FAIR_TIME.get(role, self.fair_time))
        )
        with self._lock:
            probe = role in self._probing
            self._probing.discard(role)
            if status is None:
                self._failures[role] = 0
                changed = "closed" if self._open_until.pop(role, None) is not None else None
            elif counts:
                self._failures[role] = self._failures.get(role, 0) + 1
                changed = None
                if probe or self._failures[role] >= self.threshold:
                    self._open_until[role] = self._clock() + self.pause
                    changed = "open"
            else:
                changed = None
        if changed:
            observability.event("breaker", role=role, state=changed)
