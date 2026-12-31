"""A step that keeps failing is skipped for a while, then tried again (ADR-041)."""

from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from test_budget import QUICK, RATE_LIMITED, Faulty
from test_graph import ANSWER, QUERIES, Verdicts, _plan, _search

from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.llm.breaker import BreakerOpen, CircuitBreaker
from turbine_integrity_copilot.llm.fake import ScriptedLLM


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def _breaker(**options):
    clock = Clock()
    return CircuitBreaker(clock=clock, **options), clock


def _fail(breaker, status="429", times=1, given=60.0):
    for _ in range(times):
        breaker.check("drafter")
        breaker.record("drafter", status, given)


def test_it_opens_after_three_failures_in_a_row():
    breaker, _ = _breaker()
    _fail(breaker, times=2)
    breaker.check("drafter")
    breaker.record("drafter", None)  # a success starts the count again
    _fail(breaker, times=3)
    with pytest.raises(BreakerOpen):
        breaker.check("drafter")
    breaker.check("verifier")  # each step has its own


def test_after_the_pause_one_call_tries_and_its_result_decides():
    breaker, clock = _breaker()
    _fail(breaker, times=3)
    clock.now = 31
    breaker.check("drafter")
    with pytest.raises(BreakerOpen):
        breaker.check("drafter")  # only one tries at a time
    breaker.record("drafter", "timeout", 60.0)
    with pytest.raises(BreakerOpen):
        breaker.check("drafter")
    clock.now = 62
    breaker.check("drafter")
    breaker.record("drafter", None)
    breaker.check("drafter")


@pytest.mark.parametrize(
    ("status", "given", "opens"),
    [
        ("429", 1.0, True),
        ("503", 1.0, True),
        ("transport", 1.0, True),
        ("504", 60.0, True),
        ("timeout", 60.0, True),
        ("504", 12.0, False),  # our own short deadline, not a failing service
        ("timeout", 12.0, False),
        ("400", 60.0, False),
        ("error", 60.0, False),
        ("not_made", None, False),
    ],
)
def test_only_failures_of_the_service_count(status, given, opens):
    breaker, _ = _breaker()
    _fail(breaker, status, times=3, given=given)
    if opens:
        with pytest.raises(BreakerOpen):
            breaker.check("drafter")
    else:
        breaker.check("drafter")


def test_a_quick_step_counts_a_timeout_after_ten_seconds():
    breaker, _ = _breaker()
    for _ in range(3):
        breaker.check("supervisor")
        breaker.record("supervisor", "timeout", 10.0)
    with pytest.raises(BreakerOpen):
        breaker.check("supervisor")


def test_steps_without_a_fallback_are_never_skipped():
    breaker, _ = _breaker()
    for _ in range(5):
        breaker.check("embedding")
        breaker.record("embedding", "429")
    breaker.check("embedding")


def test_an_open_breaker_gives_a_limited_result_without_calling_the_model():
    script = ScriptedLLM(*[_plan(), QUERIES] * 4)
    llm = Faulty(script, fail={"drafter": RATE_LIMITED})
    breaker, _ = _breaker()
    graph = build_graph(
        llm,
        checkpointer=InMemorySaver(),
        budgets=QUICK,
        search_documents=_search,
        search_work_orders=_search,
        breaker=breaker,
    )
    results = [
        graph.invoke(
            {"question": "Check the converter cabinet", "asset_id": "WT-01"},
            {"configurable": {"thread_id": str(number)}},
        )
        for number in range(4)
    ]
    assert [r["limited"] for r in results] == ["drafter: 429"] * 3 + ["drafter: breaker_open"]
    skipped = results[-1]
    assert skipped["status"] == "limited" and skipped["llm_calls"] == 2
    assert skipped["answer"]["passages"] and skipped["safety"] == results[0]["safety"]


def test_a_working_model_never_trips_it():
    breaker, _ = _breaker(threshold=1)
    llm = ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts())
    graph = build_graph(
        llm,
        checkpointer=InMemorySaver(),
        search_documents=_search,
        search_work_orders=_search,
        breaker=breaker,
    )
    result = graph.invoke(
        {"question": "Check the converter cabinet", "asset_id": "WT-01"},
        {"configurable": {"thread_id": "t"}},
    )
    assert result["limited"] is None
    breaker.check("drafter")
    breaker.check("verifier")
