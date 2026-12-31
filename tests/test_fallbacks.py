"""A planning or search failure still gives a limited result (REL-01, ADR-042)."""

from __future__ import annotations

import time

from test_budget import HUNG, QUICK, RATE_LIMITED, Faulty
from test_graph import ANSWER, PASSAGE, QUERIES, TASK, Verdicts, _plan, _run

from turbine_integrity_copilot.agents import safety
from turbine_integrity_copilot.llm.fake import ScriptedLLM
from turbine_integrity_copilot.retrieval.bm25 import Hit

EVERY_HAZARD = {rule.hazard for rule in safety.RULES}


def _hybrid_down(how):
    """A search whose embedding call fails; keyword search still works."""

    def search(query, *, retriever="hybrid", **_filters):
        if retriever != "bm25":
            how()
        return [Hit(PASSAGE, 1.0)]

    return search


def _raise():
    raise RATE_LIMITED


def _hang():
    time.sleep(HUNG)


def _timed(llm, **options):
    started = time.monotonic()
    _, result = _run(llm, budgets=QUICK, **options)
    assert time.monotonic() - started < QUICK.seconds
    return result


def _script():
    return ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts())


def test_without_a_plan_nothing_is_drafted_and_every_safety_rule_is_shown():  # F5
    script = ScriptedLLM()
    result = _timed(Faulty(script, hang={"supervisor"}))
    assert result["status"] == "limited" and result["limited"] == "supervisor: timeout"
    assert set(result["hazards"]) == EVERY_HAZARD
    assert result["answer"]["passages"] and result["answer"]["quotes"] == []
    assert "not checked for scope" in result["answer"]["limited"]["statement"]
    assert script.calls == []


def test_without_a_plan_a_job_is_never_raised():
    result = _timed(
        Faulty(ScriptedLLM(), fail={"supervisor": RATE_LIMITED}),
        question=f"Raise a work order: {TASK}",
    )
    assert "__interrupt__" not in result and result["answer"]["work_order"] is None
    assert result["status"] == "limited" and result["limited"] == "supervisor: 429"


def test_without_written_queries_the_question_is_searched_and_answered():
    result = _timed(
        Faulty(ScriptedLLM(_plan(), ANSWER, Verdicts()), fail={"retrieval": RATE_LIMITED})
    )
    assert result["status"] == "answered" and result["limited"] == "retrieval: 429"
    assert result["answer"]["quotes"] and result["answer"]["passages"]
    assert "search was reduced" in result["answer"]["limited"]["statement"]


def test_keyword_search_stands_in_when_the_embedding_fails_or_hangs():  # F6
    for how, why in ((_raise, "search: 429"), (_hang, "search: timeout")):
        search = _hybrid_down(how)
        result = _timed(_script(), search=search)
        assert result["status"] == "answered" and result["limited"] == why
        assert result["answer"]["quotes"]


def test_no_answer_from_a_reduced_search_says_so():
    nothing = ANSWER.model_copy(update={"answerable": False, "quotes": [], "summary": []})
    llm = ScriptedLLM(_plan(), QUERIES, nothing)
    result = _timed(llm, search=_hybrid_down(_raise))
    assert result["status"] == "unanswered"
    assert result["answer"]["limited"]["reason"] == "search: 429"


def test_when_every_call_hangs_there_is_still_a_result_in_time():  # F7
    llm = Faulty(ScriptedLLM(), hang={"supervisor", "retrieval", "drafter", "verifier"})
    search = _hybrid_down(_hang)
    result = _timed(llm, search=search)
    assert result["status"] == "limited" and result["answer"]["passages"]
    assert set(result["hazards"]) == EVERY_HAZARD
