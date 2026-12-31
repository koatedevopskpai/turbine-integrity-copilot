"""A request marked as a job reaches confirmation even when planning fails (ADR-042)."""

from __future__ import annotations

import time

import pytest
from api_helpers import app_for, call
from langgraph.checkpoint.memory import InMemorySaver
from test_api import APPROVER, ASKER
from test_budget import QUICK, RATE_LIMITED, Faulty
from test_fallbacks import EVERY_HAZARD, _hang, _hybrid_down
from test_graph import (
    ANSWER,
    AUTHORISE,
    CONFIG,
    ISSUER,
    QUERIES,
    TASK,
    Verdicts,
    _plan,
    _resume,
    _search,
)

from turbine_integrity_copilot import auth, procedures
from turbine_integrity_copilot.agents import safety
from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.llm.fake import ScriptedLLM

JOB = {"question": "Investigate the yaw fault", "asset_id": "WT-01", "is_job": True}
EVERY_CALL_HANGS = {"supervisor", "retrieval", "drafter", "verifier"}


def _graph(llm, **options):
    options.setdefault("search_documents", _search)
    options.setdefault("search_work_orders", _search)
    options.setdefault("authorise", AUTHORISE)
    return build_graph(llm, checkpointer=InMemorySaver(), **options)


def _no_planner(**options):
    return _graph(Faulty(ScriptedLLM(), fail={"supervisor": RATE_LIMITED}), **options)


def test_with_every_model_call_hung_a_marked_job_still_completes_in_time():
    search = _hybrid_down(_hang)
    graph = _graph(
        Faulty(ScriptedLLM(), hang=EVERY_CALL_HANGS),
        budgets=QUICK,
        search_documents=search,
        search_work_orders=search,
    )
    started = time.monotonic()
    paused = graph.invoke(dict(JOB), CONFIG)
    assert time.monotonic() - started < QUICK.seconds
    asked = paused["__interrupt__"][0].value
    assert asked["suggested_task_type"] is None
    assert asked["options"] == procedures.task_types()
    assert asked["limited"].startswith("supervisor:")
    assert {r["hazard"] for r in asked["safety"]} == EVERY_HAZARD

    started = time.monotonic()
    result = _resume(graph, {"task_type": TASK})
    assert time.monotonic() - started < QUICK.seconds
    found = procedures.approved(TASK, "WT-01")
    order = result["__interrupt__"][0].value["work_order"]
    assert [s["text"] for s in order["steps"]] == [s.text for s in found.required_steps]
    assert result["status"] == "awaiting_approval" and result["limited"].startswith("supervisor:")
    assert "a person chose" in result["answer"]["limited"]["statement"]
    keyword = safety.hazards_in(JOB["question"])
    assert set(result["hazards"]) == keyword | set(found.hazards)
    assert _resume(graph, {"approved": True})["status"] == "approved"


def test_a_marked_job_is_confirmed_even_if_the_planner_calls_it_a_question():
    graph = _graph(ScriptedLLM(_plan(task_type=TASK), QUERIES, ANSWER, Verdicts()))
    paused = graph.invoke(dict(JOB), CONFIG)
    assert paused["__interrupt__"][0].value["suggested_task_type"] == TASK
    result = _resume(graph, {"task_type": TASK})
    assert result["status"] == "awaiting_approval" and result["limited"] is None


def test_choosing_no_task_gives_no_work_order():
    graph = _no_planner()
    graph.invoke(dict(JOB), CONFIG)
    result = _resume(graph, {"task_type": None})
    assert result["status"] == "limited" and result["answer"]["work_order"] is None
    assert "no approved procedure" in result["answer"]["work_order_note"]
    assert set(result["hazards"]) == EVERY_HAZARD


def test_a_task_without_a_procedure_gives_no_work_order(monkeypatch):
    monkeypatch.setattr(procedures, "approved", lambda *_: None)
    graph = _no_planner()
    graph.invoke(dict(JOB), CONFIG)
    result = _resume(graph, {"task_type": TASK})
    assert result["answer"]["work_order"] is None
    assert "no approved procedure" in result["answer"]["work_order_note"]


def test_a_marked_job_without_an_asset_is_referred():
    result = _no_planner().invoke(JOB | {"asset_id": None}, CONFIG)
    assert "__interrupt__" not in result and result["status"] == "limited"
    assert result["answer"]["work_order_note"] == "No work order: an asset ID is needed."


def test_an_unconfirmed_marked_job_goes_no_further():
    graph = _no_planner(authorise=None)  # nothing can be confirmed
    graph.invoke(dict(JOB), CONFIG)
    result = _resume(graph, {"task_type": TASK})
    assert result["__interrupt__"][0].value["error"]
    assert result.get("procedure") is None and result.get("answer") is None


@pytest.mark.parametrize("flag", [{"is_job": False}, {}])
def test_an_unmarked_request_is_never_a_job_when_planning_fails(flag):
    request = {k: v for k, v in JOB.items() if k != "is_job"} | flag
    result = _no_planner().invoke(request, CONFIG)
    assert "__interrupt__" not in result and result["answer"]["work_order"] is None
    assert "marked as a job" in result["answer"]["limited"]["statement"]


def test_over_the_web_api_a_marked_job_needs_two_people():
    llm = Faulty(ScriptedLLM(), fail={"supervisor": RATE_LIMITED})
    app = app_for(llm, InMemorySaver())
    status, body = call(app, "POST", "/requests", ASKER, json=JOB)
    assert status == 201 and body["waiting_for"]["action"] == "confirm"
    path = f"/requests/{body['request_id']}"
    assert call(app, "POST", f"{path}/confirm", ASKER, json={"task_type": TASK})[0] == 403
    scopes = [auth.CONFIRM_SCOPE, auth.APPROVE_SCOPE]
    both = ISSUER.token("both", auth.WORKFLOW_AUDIENCE, scopes)
    status, body = call(app, "POST", f"{path}/confirm", both, json={"task_type": TASK})
    assert body["waiting_for"]["action"] == "approve" and body["limited"] == "supervisor: 429"
    assert call(app, "POST", f"{path}/approve", both, json={"approved": True})[0] == 403
    assert call(app, "POST", f"{path}/approve", APPROVER, json={"approved": True})[0] == 200
