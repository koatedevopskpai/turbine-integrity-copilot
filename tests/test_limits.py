"""Per-client limits on the services that spend money or memory (SEC-06)."""

from __future__ import annotations

from turbine_integrity_copilot import limits
from turbine_integrity_copilot.limits import RateLimiter


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_the_defaults_are_the_values_the_owner_set():
    assert (
        limits.INSPECTIONS_PER_MINUTE,
        limits.INSPECTIONS_PER_DAY,
        limits.INSPECTIONS_PER_DAY_ALL_CLIENTS,
        limits.TOOL_CALLS_PER_MINUTE,
    ) == (10, 100, 500, 60)


def test_the_minute_window_slides_and_clients_are_separate():
    clock = Clock()
    limiter = RateLimiter(2, clock=clock)
    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]
    assert limiter.allow("b")
    clock.now = 59.9
    assert not limiter.allow("a")
    clock.now = 60.0
    assert limiter.allow("a")


def test_a_refused_request_does_not_count():
    clock = Clock()
    limiter = RateLimiter(1, clock=clock)
    assert limiter.allow("a")
    for second in range(1, 60):
        clock.now = float(second)
        assert not limiter.allow("a")
    clock.now = 60.0
    assert limiter.allow("a")


def test_the_daily_limit_holds_after_the_minute_has_passed():
    clock = Clock()
    limiter = RateLimiter(10, per_day=3, clock=clock)
    for hour in range(3):
        clock.now = hour * 3600.0
        assert limiter.allow("a")
    clock.now = 4 * 3600.0
    assert not limiter.allow("a") and limiter.allow("b")
    clock.now = 86_400.0
    assert limiter.allow("a")


def test_all_clients_share_one_daily_total():
    limiter = RateLimiter(10, per_day=10, total_per_day=2, clock=Clock())
    assert limiter.allow("a") and limiter.allow("b")
    assert not limiter.allow("c")
