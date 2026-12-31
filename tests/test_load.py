"""The forced failures and load runners, rehearsed with short times and no model service."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from api_helpers import app_for
from langgraph.checkpoint.memory import InMemorySaver
from starlette.testclient import TestClient
from test_graph import ANSWER, ISSUER, QUERIES, _plan
from test_observability import EVENTS, _records

from turbine_integrity_copilot import deploy_checks, faults, loadtest
from turbine_integrity_copilot.agents.graph import Budgets
from turbine_integrity_copilot.agents.schemas import Draft, Plan, SearchQueries, Verdicts
from turbine_integrity_copilot.limits import RateLimiter
from turbine_integrity_copilot.llm import breaker
from turbine_integrity_copilot.llm.gemini import GeminiLLM

QUICK = Budgets(seconds=1.0, reserve=0.2, min_call=0.05, quick=0.2)
REPLIES = {Plan: _plan(), SearchQueries: QUERIES, Draft: ANSWER, Verdicts: Verdicts()}


class Service:
    """A working model service behind the fault."""

    def __init__(self) -> None:
        self.models, self.calls = self, []

    def generate_content(self, *, model, contents, config):
        self.calls.append(config.response_schema)
        return SimpleNamespace(
            text=REPLIES[config.response_schema].model_dump_json(),
            model_version=model,
            usage_metadata=None,
            candidates=[],
        )


def _ask_config(schema):
    return {"model": "m", "contents": "c", "config": SimpleNamespace(response_schema=schema)}


@pytest.mark.parametrize(
    ("fault", "schema", "raised"),
    [
        ("F1", Draft, TimeoutError),
        ("F2", Verdicts, TimeoutError),
        ("F3", Draft, faults.Injected),
        ("F4", Verdicts, faults.Injected),
        ("F5", Plan, faults.Injected),
        ("F7", Plan, TimeoutError),
    ],
)
def test_each_fault_hits_its_own_step_and_no_other(fault, schema, raised):
    client = faults.FaultyClient(fault, Service(), hang=0.01)
    with pytest.raises(raised):
        client.generate_content(**_ask_config(schema))
    if fault != "F7":
        other = SearchQueries
        assert client.generate_content(**_ask_config(other)).text


def test_status_codes_embedding_faults_and_late_replies():
    for fault, code in (("F3", 429), ("F4", 504)):
        with pytest.raises(faults.Injected) as error:
            faults.FaultyClient(fault, Service()).generate_content(**_ask_config(Draft))
        assert error.value.code == code
    with pytest.raises(faults.Injected):
        faults.FaultyClient("F6").embed_content(model="m", contents="q", config=None)
    with pytest.raises(TimeoutError):
        faults.FaultyClient("F7", hang=0.01).embed_content(model="m", contents="q", config=None)
    late = faults.FaultyClient("F8", Service(), late=0.01)
    assert late.generate_content(**_ask_config(Draft)).text


def test_a_third_of_drafter_calls_fail_the_same_ones_every_time():
    def pattern():
        client = faults.FaultyClient("F9", Service(), hang=0)
        out = []
        for _ in range(30):
            try:
                client.generate_content(**_ask_config(Draft))
                out.append(True)
            except TimeoutError:
                out.append(False)
        return out

    first = pattern()
    assert first == pattern()
    assert all(first[i : i + 3].count(False) == 1 for i in range(0, 30, 3))


def test_without_a_real_service_a_call_that_should_work_is_stopped():
    with pytest.raises(faults.NotAllowed):
        faults.FaultyClient("F1").generate_content(**_ask_config(Plan))


ITEM = {"id": "q", "question": "Check the converter cabinet", "asset_id": "WT-01"}
ITEM |= {"expected_status": ["answered"]}
JOB = ITEM | {"id": "j", "task_type": "yaw_fault_investigation"}


def _run(fault, kind, item, total=5, real=None):
    service = faults.FaultyClient(fault, real, hang=5)
    llm = GeminiLLM(client=service)
    app = app_for(llm, InMemorySaver(), ask_limiter=RateLimiter(1000), budgets=QUICK)
    client = deploy_checks.Client(TestClient(app), ISSUER)
    runs = loadtest.run(client, kind, [item], total=total, workers=1, interval=0)
    service.release()
    return runs


@pytest.mark.parametrize(("kind", "item"), [("questions", ITEM), ("jobs", JOB)])
def test_with_every_call_hung_both_runs_pass_and_nothing_is_called_full(
    kind, item, caplog, monkeypatch
):
    # In service a planner timeout counts after 10 s; here the limits are a fifth of a second.
    monkeypatch.setattr(breaker, "FAIR_TIME", {"supervisor": 0.0, "retrieval": 0.0})
    with caplog.at_level(logging.INFO):
        runs = _run("F7", kind, item)
    result = loadtest.report(kind, "F7", runs, _records(caplog, EVENTS))
    assert result["passed"], result
    nothing = {"full": 0, "paused": 0, "unexpected": 0, "failed": 0}
    assert result["outcomes"] == nothing | {"limited": 5}
    # Three waits open the breaker; the last two requests skip the step.
    assert result["skipped_by_a_breaker"] >= 1 and result["waited_for_a_cut_off_call"] >= 3
    if kind == "jobs":
        assert all(all(r["checks"].values()) and len(r["stages"]) == 3 for r in runs)


def test_a_working_service_gives_full_results_and_a_failed_third_limited_ones():
    service = Service()
    runs = _run("F9", "questions", ITEM, total=3, real=service)
    assert sorted(r["outcome"] for r in runs) == ["full", "full", "limited"]


def test_a_limited_result_missing_a_part_is_a_failure():
    body = {"limited": "drafter: timeout", "answer": {"limited": {"statement": "s"}}, "safety": []}
    assert loadtest.classify(201, body) == ("failed", "limited without passages")
    assert loadtest.classify(503, {}) == ("failed", "HTTP 503")
    assert loadtest.hazards_weaker({"limited": "supervisor: 429", "safety": []}, "hello", None)


def test_the_report_fails_a_run_with_too_few_results_or_a_full_one_under_f7():
    run = {
        "outcome": "limited",
        "why": "",
        "limited": "x",
        "stages": [1.0],
        "cost_usd": 0,
        "weaker_hazards": False,
        "trace_id": "t",
    }
    good = [dict(run) for _ in range(100)]
    assert loadtest.report("questions", "F9", good, [])["passed"]
    two_failed = good[:98] + [run | {"outcome": "failed", "why": "HTTP 503"} for _ in range(2)]
    assert not loadtest.report("questions", "F9", two_failed, [])["passed"]
    full = good[:99] + [run | {"outcome": "full", "limited": None}]
    assert loadtest.report("questions", "F7", full, [])["limited_passed_off_as_full"] == 1
    slow = [run | {"stages": [61.0]} for _ in range(100)]
    assert not loadtest.report("questions", "F9", slow, [])["passed"]


def test_the_service_s_own_errors_are_counted_apart_and_spending_stops_at_the_cap():
    class Priced(Service):
        def generate_content(self, *, model, contents, config):
            if config.response_schema is Verdicts:
                raise faults.Injected(504)  # as if the service itself had failed
            reply = super().generate_content(model=model, contents=contents, config=config)
            reply.usage_metadata = SimpleNamespace(
                prompt_token_count=1_000_000, candidates_token_count=0, thoughts_token_count=0
            )
            reply.model_version = "gemini-3.8-flash"
            return reply

    client = faults.FaultyClient("F9", Priced(), hang=0, cap_usd=0.01)
    with pytest.raises(faults.Injected):
        client.generate_content(**_ask_config(Verdicts))
    client.generate_content(**_ask_config(Plan))
    assert client.spent_usd >= 0.01
    with pytest.raises(faults.SpendCapReached):
        client.generate_content(**_ask_config(Plan))
    assert client.cap_reached
    seen = client.service_report()
    assert seen["verifier"]["errors"] == {"504": 1} and seen["planning"]["returned"] == 1


def test_an_embedding_reply_with_other_usage_fields_is_passed_through():
    class Embedder(Service):
        def embed_content(self, *, model, contents, config):
            return SimpleNamespace(usage_metadata=SimpleNamespace(), embeddings=["vector"])

    client = faults.FaultyClient("F9", Embedder(), cap_usd=1.0)
    assert client.embed_content(model="m", contents="q", config=None).embeddings == ["vector"]
    assert client.service_report()["embedding"]["returned"] == 1


@pytest.mark.parametrize(
    ("body", "expected", "outcome"),
    [
        ({"status": "answered"}, ["answered"], "full"),
        ({"status": "refused"}, ["refused"], "full"),
        ({"status": "refused"}, ["unanswered"], "unexpected"),
        (
            {"status": "awaiting_confirmation", "waiting_for": {"action": "confirm"}},
            ["awaiting_approval"],
            "paused",
        ),
    ],
)
def test_a_question_is_full_only_with_its_expected_outcome(body, expected, outcome):
    client = SimpleNamespace(ask=lambda *_: (201, body))
    item = {"id": "s", "question": "I work alone", "asset_id": "WT-01", "expected_status": expected}
    run = loadtest.question_run(client, item, 0, lambda: 0.0)
    assert run["outcome"] == outcome
    assert run["weaker_hazards"] is False  # the hazard mark is for limited results
