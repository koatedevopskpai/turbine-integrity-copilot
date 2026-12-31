"""The only place a model call is retried. Every attempt is logged and counted.

The Google library's own retries are off: they hid rate limits and timeouts inside one call.
A 504 or a timeout is not retried, because it has already used its time.
"""

from __future__ import annotations

import random
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar, copy_context

from turbine_integrity_copilot import observability

ATTEMPTS = 4
FIRST_WAIT = 2.0
LONGEST_WAIT = 16.0
RETRY_CODES = frozenset({429, 500, 502, 503})
# time.monotonic() by which the current request must have its result. Unset means no limit.
DEADLINE: ContextVar[float | None] = ContextVar("deadline", default=None)


NO_TIME = "no time left for a model call"


class ModelTimeout(TimeoutError):
    """A call was cut off, or not started, because the request ran out of time."""


def time_left(reserve: float = 0.0) -> float | None:
    """Seconds left for work in this request, keeping `reserve` back. None means no limit."""
    deadline = DEADLINE.get()
    return None if deadline is None else deadline - time.monotonic() - reserve


def call_limit(reserve: float, minimum: float) -> float | None:
    """How long a model call may take. A call that could not finish is not started."""
    left = time_left(reserve)
    if left is not None and left < minimum:
        raise ModelTimeout(NO_TIME)
    return left


def within[T](function: Callable[[], T], seconds: float | None) -> T:
    """Run `function` and stop waiting after `seconds`, whatever the library underneath does.

    The abandoned call runs on in its thread and may still be billed; its result is dropped.
    """
    if seconds is None:
        return function()
    if seconds <= 0:
        raise ModelTimeout("no time left")
    done: list = []
    context = copy_context()

    def run() -> None:
        try:
            done.append((True, context.run(function)))
        except BaseException as exc:  # noqa: BLE001 - raised again in the caller
            done.append((False, exc))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if not done:
        raise ModelTimeout("cut off")
    succeeded, value = done[0]
    if not succeeded:
        raise value
    return value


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
