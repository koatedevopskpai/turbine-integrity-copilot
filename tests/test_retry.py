"""Model calls are retried by one visible policy, never by the client library."""

from __future__ import annotations

import json
import logging
import time

import httpx
import pytest
from google.genai import errors

from turbine_integrity_copilot.llm import gemini, retry


def _api_error(code: int, headers: dict | None = None):
    response = httpx.Response(code, headers=headers or {})
    return errors.APIError(code, {"error": {"message": "secret detail"}}, response)


def _run(outcomes, caplog, **options):
    """Play the outcomes in turn and return the result, the waits and the logged attempts."""
    queue, waits = list(outcomes), []

    def function():
        value = queue.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    caplog.set_level(logging.INFO, "turbine_integrity_copilot.events")
    events = logging.getLogger("turbine_integrity_copilot.events")
    events.addHandler(caplog.handler)
    try:
        options = {"sleep": waits.append, "jitter": lambda: 1.0} | options
        try:
            result = retry.call(function, role="drafter", model="m", **options)
        except Exception as exc:  # noqa: BLE001 - the test asserts on it
            result = exc
    finally:
        events.removeHandler(caplog.handler)
    seen = {r.getMessage(): json.loads(r.getMessage()) for r in caplog.records}
    attempts = [e for e in seen.values() if e["event"] == "model_attempt"]
    assert "secret detail" not in json.dumps(attempts)
    return result, waits, attempts


def test_each_429_is_logged_before_the_retry_that_follows_it(caplog):
    result, waits, attempts = _run([_api_error(429), _api_error(503), "ok"], caplog)
    assert result == "ok" and waits == [2.0, 4.0]
    assert [(a["attempt"], a["status"], a.get("decision")) for a in attempts] == [
        (1, "429", "retry"),
        (2, "503", "retry"),
        (3, "ok", None),
    ]


def test_the_wait_the_service_asks_for_is_respected(caplog):
    _, waits, attempts = _run([_api_error(429, {"retry-after": "9"}), "ok"], caplog)
    assert waits == [9.0] and attempts[0]["retry_after_s"] == 9.0


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (_api_error(504), "504"),
        (_api_error(400), "400"),
        (httpx.ReadTimeout("slow"), "timeout"),
        (ValueError("bad reply"), "error"),
    ],
)
def test_time_used_up_or_a_bad_request_is_not_retried(failure, status, caplog):
    result, waits, attempts = _run([failure, "ok"], caplog)
    assert result is failure and waits == []
    assert [(a["status"], a["decision"]) for a in attempts] == [(status, "not_retryable")]


def test_it_gives_up_after_the_last_attempt(caplog):
    result, waits, attempts = _run([_api_error(429)] * 4, caplog)
    assert isinstance(result, errors.APIError) and len(waits) == 3
    assert attempts[-1]["decision"] == "attempts_used" and len(attempts) == 4


def test_it_does_not_wait_past_the_deadline(caplog):
    token = retry.DEADLINE.set(time.monotonic() + 1.0)
    try:
        result, waits, attempts = _run([_api_error(429), "ok"], caplog)
    finally:
        retry.DEADLINE.reset(token)
    assert isinstance(result, errors.APIError) and waits == []
    assert attempts[0]["decision"] == "no_time_left"


def test_the_library_makes_one_attempt(monkeypatch):
    built = {}
    monkeypatch.setattr("google.genai.Client", lambda **kwargs: built.update(kwargs))
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "test-project")
    gemini.vertex_client(10.0)
    assert built["http_options"].retry_options is None
