"""The only place a model call is retried. Every attempt is logged and counted.

The Google library's own retries are off: they hid rate limits and timeouts inside one call.
A 504 or a timeout is not retried, because it has already used its time.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from contextvars import ContextVar

from turbine_integrity_copilot import observability

ATTEMPTS = 4
FIRST_WAIT = 2.0
LONGEST_WAIT = 16.0
RETRY_CODES = frozenset({429, 500, 502, 503})
# time.monotonic() by which the current request must have its result. Unset means no limit.
DEADLINE: ContextVar[float | None] = ContextVar("deadline", default=None)


def status_of(exc: BaseException) -> str:
    """A short label for a failed attempt: the status code, `timeout`, `transport` or `error`."""
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return str(code)
    names = {cls.__name__ for cls in type(exc).__mro__}
    if names & {"TimeoutException", "TimeoutError"}:
        return "timeout"
    if names & {"TransportError", "ConnectionError"}:
        return "transport"
    return "error"


def retry_after(exc: BaseException) -> float | None:
    """The wait the service asked for, in seconds, if it gave one as a number."""
    headers = getattr(getattr(exc, "response", None), "headers", None)
    try:
        seconds = float(headers.get("retry-after"))
    except (AttributeError, TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


def call[T](
    function: Callable[[], T],
    *,
    role: str,
    model: str,
    attempts: int = ATTEMPTS,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    jitter: Callable[[], float] = random.random,
) -> T:
    """Run `function`, retrying only what may succeed on a second try, within the deadline."""
    waited = 0.0
    for attempt in range(1, attempts + 1):
        started = clock()
        fields = {"role": role, "model": model, "attempt": attempt, "max_attempts": attempts}
        fields["waited_ms"] = round(waited * 1000)
        try:
            result = function()
        except Exception as exc:
            status = status_of(exc)
            asked = retry_after(exc)
            deadline = DEADLINE.get()
            left = None if deadline is None else deadline - clock()
            retryable = status == "transport" or getattr(exc, "code", None) in RETRY_CODES
            backoff = min(FIRST_WAIT * 2 ** (attempt - 1), LONGEST_WAIT) * (0.5 + jitter() / 2)
            waited = backoff if asked is None else max(asked, backoff)
            if not retryable:
                decision = "not_retryable"
            elif attempt == attempts:
                decision = "attempts_used"
            elif left is not None and waited >= left:
                decision = "no_time_left"
            else:
                decision = "retry"
            observability.event(
                "model_attempt",
                **fields,
                status=status,
                ms=round((clock() - started) * 1000),
                decision=decision,
                retry_after_s=asked,
                budget_left_ms=None if left is None else round(left * 1000),
            )
            if decision != "retry":
                raise
            sleep(waited)
        else:
            observability.event(
                "model_attempt", **fields, status="ok", ms=round((clock() - started) * 1000)
            )
            return result
    raise ValueError("attempts must be at least 1")
