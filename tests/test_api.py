"""The workflow over HTTP (API-01)."""

from __future__ import annotations

import json

import pytest
from api_helpers import (
    APPROVER,
    ASKER,
    JOB,
    OTHER,
    PLANNER,
    QUESTION,
    app_for,
    call,
    script,
    token,
)
from langgraph.checkpoint.memory import InMemorySaver
from test_graph import TASK

from turbine_integrity_copilot import auth
from turbine_integrity_copilot.limits import RateLimiter


def _app(job=True, saver=None, **options):
    return app_for(script(job), saver or InMemorySaver(), **options)


def _paused(app):
    status, body = call(app, "POST", "/requests", ASKER, json=JOB)
    assert status == 201 and body["status"] == "awaiting_confirmation"
    return f"/requests/{body['request_id']}"


def _confirm(app, path, bearer=PLANNER):
    return call(app, "POST", f"{path}/confirm", bearer, json={"task_type": TASK})


def test_a_question_is_answered_and_its_owner_can_read_it():
    app = _app(job=False)
    status, body = call(app, "POST", "/requests", ASKER, json=QUESTION)
    assert status == 201 and body["status"] == "answered" and body["answer"]["quotes"]
    assert call(app, "GET", f"/requests/{body['request_id']}", ASKER) == (200, body)


def test_a_job_is_confirmed_by_one_person_and_approved_by_another():
    app = _app()
    path = _paused(app)
    status, body = _confirm(app, path)
    assert status == 200 and body["waiting_for"]["action"] == "approve"
    assert body["task_confirmation"]["confirmed_by"] == "planner"
    status, body = call(app, "POST", f"{path}/approve", APPROVER, json={"approved": True})
    assert status == 200 and body["status"] == "approved"
    assert body["approval"] == {"approved": True, "approver": "approver"}
    again = call(app, "POST", f"{path}/approve", APPROVER, json={"approved": False})
    assert again == (409, {"error": "this request is not waiting for that"})


def test_the_person_who_confirmed_cannot_approve():
    app = _app()
    path = _paused(app)
    both = token("planner", auth.CONFIRM_SCOPE, auth.APPROVE_SCOPE)
    assert _confirm(app, path, both)[0] == 200
    status, body = call(app, "POST", f"{path}/approve", both, json={"approved": True})
    assert status == 403 and "cannot approve" in body["error"]
    assert call(app, "GET", path, ASKER)[1]["status"] == "awaiting_approval"
    assert call(app, "POST", f"{path}/approve", APPROVER, json={"approved": True})[0] == 200


@pytest.mark.parametrize(
    "bearer",
    [
        None,
        "not-a-token",
        token("asker", auth.ASK_SCOPE, ttl=-120),
        token("asker", auth.ASK_SCOPE, audience=auth.MCP_AUDIENCE),
        auth.LocalIssuer().token("asker", auth.WORKFLOW_AUDIENCE, [auth.ASK_SCOPE]),
    ],
)
def test_calls_without_a_valid_token_are_refused(bearer):
    app = _app()
    for method, path in [("POST", "/requests"), ("GET", f"/requests/{'0' * 32}")]:
        assert call(app, method, path, bearer, json=JOB)[0] == 401


def test_each_call_needs_its_own_scope():
    app = _app()
    path = _paused(app)
    assert call(app, "POST", "/requests", PLANNER, json=JOB)[0] == 403
    assert _confirm(app, path, APPROVER)[0] == 403
    assert call(app, "POST", f"{path}/approve", ASKER, json={"approved": True})[0] == 403


def test_another_client_cannot_read_or_find_a_request():
    app = _app()
    path = _paused(app)
    assert call(app, "GET", path, OTHER) == (404, {"error": "not found"})
    assert call(app, "GET", f"/requests/{'f' * 32}", ASKER) == (404, {"error": "not found"})
    assert call(app, "GET", "/requests/1", ASKER)[0] == 404
    assert call(app, "GET", path, PLANNER)[0] == 200


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"[]",
        b'{"question": ""}',
        b'{"question": "x", "owner": "someone-else"}',
        b'{"question": "x", "image_id": "../secret"}',
        json.dumps({"question": "x" * 1001}).encode(),
    ],
)
def test_a_bad_body_is_refused_without_repeating_it(content):
    status, body = call(_app(), "POST", "/requests", ASKER, content=content)
    assert status == 422 and body == {"error": "the request body is not valid"}


def test_an_oversized_body_is_refused():
    status, _ = call(_app(), "POST", "/requests", ASKER, content=b" " * 9000)
    assert status == 413


def test_asking_is_limited_per_client():
    app = _app(job=False, ask_limiter=RateLimiter(1))
    assert call(app, "POST", "/requests", ASKER, json=QUESTION)[0] == 201
    assert call(app, "POST", "/requests", ASKER, json=QUESTION)[0] == 429


def test_a_paused_request_survives_a_new_server():
    saver = InMemorySaver()
    path = _paused(_app(saver=saver))
    fresh = app_for(script(True), saver)
    assert call(fresh, "GET", path, ASKER)[1]["status"] == "awaiting_confirmation"


def test_an_unexpected_error_gives_no_detail():
    class Broken(InMemorySaver):
        def get_tuple(self, config):
            raise RuntimeError("password=secret")

    status, body = call(_app(saver=Broken()), "GET", f"/requests/{'0' * 32}", ASKER)
    assert status == 503 and "secret" not in json.dumps(body)


def test_health_needs_no_token_and_says_nothing_else():
    assert call(_app(), "GET", "/health") == (200, {"status": "ok"})
