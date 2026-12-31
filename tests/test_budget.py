"""A slow or failing model gives a limited result within the time budget (REL-01, ADR-038)."""

from __future__ import annotations

import time

import httpx
import pytest
from google.genai import errors
from test_graph import ANSWER, QUERIES, TASK, Verdicts, _plan, _resume, _run

from turbine_integrity_copilot import procedures, scenarios
from turbine_integrity_copilot.agents.graph import Budgets
from turbine_integrity_copilot.llm import retry
from turbine_integrity_copilot.llm.fake import ScriptedLLM

# A one second budget stands in for 60 s; a hung call would take far longer.
QUICK = Budgets(seconds=1.0, reserve=0.2, min_call=0.05, quick=0.2)
HUNG = 30.0
RATE_LIMITED = errors.APIError(429, {"error": {}}, httpx.Response(429))


class Faulty:
    """A scripted model in which chosen roles hang, answer late or raise."""

    def __init__(self, script, *, hang=(), late=None, fail=None) -> None:
        self.script, self.hang, self.late, self.fail = script, hang, late or {}, fail or {}

    def generate(self, role, system, prompt, schema):
        if role in self.hang:
            time.sleep(HUNG)
        if role in self.fail:
            raise self.fail[role]
        time.sleep(self.late.get(role, 0))
        return self.script.generate(role, system, prompt, schema)


def _timed(llm, **options):
    started = time.monotonic()
    graph, result = _run(llm, budgets=QUICK, **options)
    return graph, result, time.monotonic() - started


def _full():
    return _run(ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts()), budgets=QUICK)[1]


@pytest.mark.parametrize(
    ("faults", "reason"),
    [
        ({"hang": {"drafter"}}, "drafter: timeout"),  # F1
        ({"late": {"drafter": 1.5}}, "drafter: timeout"),  # F8: the reply comes too late
        ({"fail": {"drafter": RATE_LIMITED}}, "drafter: 429"),  # F3
    ],
)
def test_without_a_draft_the_passages_and_safety_rules_are_returned_in_time(faults, reason):
    llm = Faulty(ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts()), **faults)
    _, result, seconds = _timed(llm)
    answer = result["answer"]
    assert seconds < QUICK.seconds
    # Without a draft it cannot be said that the question was answered.
    assert result["status"] == "limited" and result["limited"] == reason
    assert answer["limited"]["reason"] == reason
    assert "No summary was generated" in answer["limited"]["statement"]
    assert answer["passages"][0]["id"] == "doc#1" and answer["passages"][0]["basis"]
    assert answer["quotes"] == [] and answer["summary_unverified"] == []
    full = _full()
    assert answer["safety"] == full["safety"] and result["hazards"] == full["hazards"]


def test_an_unchecked_summary_is_withheld_and_the_quotes_stay():  # F2
    llm = Faulty(ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts()), hang={"verifier"})
    _, result, seconds = _timed(llm)
    answer = result["answer"]
    assert seconds < QUICK.seconds and result["limited"] == "verifier: timeout"
    assert result["status"] == "answered"  # the draft judged it and its quotes passed
    assert answer["quotes"] and answer["summary_unverified"] == []
    assert answer["withheld_claims"]["reasons"] == {"summary_not_checked": 1}
    assert "could not be checked" in answer["limited"]["statement"]


def test_a_full_answer_is_not_marked_limited():
    full = _full()
    assert full["limited"] is None and "limited" not in full["answer"]
    assert "passages" not in full["answer"]


def test_a_limited_job_has_every_procedure_step_and_still_waits_for_approval():
    plan = _plan(wants_work_order=True, task_type=TASK)
    llm = Faulty(ScriptedLLM(plan, QUERIES), hang={"drafter"})
    graph, paused, seconds = _timed(llm, question="Investigate the yaw fault")
    assert seconds < QUICK.seconds
    result = _resume(graph, {"task_type": TASK})
    order = result["__interrupt__"][0].value["work_order"]
    steps = procedures.approved(TASK, "WT-01").required_steps
    assert [s["text"] for s in order["steps"]] == [s.text for s in steps]
    assert result["status"] == "awaiting_approval" and result["limited"] == "drafter: timeout"
    assert any("Limited result" in warning for warning in order["warnings"])
    assert _resume(graph, {"approved": True})["status"] == "approved"


def test_a_call_that_cannot_finish_is_not_started():
    script = ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts())
    budgets = Budgets(seconds=1.0, reserve=0.2, min_call=0.5)
    llm = Faulty(script, late={"retrieval": 0.5})
    _, result = _run(llm, budgets=budgets)
    assert result["limited"] == "drafter: timeout"
    assert [role for role, _, _ in script.calls] == ["supervisor", "retrieval"]


def test_waiting_for_a_person_does_not_use_the_next_stretch():
    plan = _plan(wants_work_order=True, task_type=TASK)
    graph, _ = _run(
        ScriptedLLM(plan, QUERIES, ANSWER, Verdicts()),
        budgets=QUICK,
        question="Investigate the yaw fault",
    )
    time.sleep(QUICK.seconds)
    result = _resume(graph, {"task_type": TASK})
    assert result["limited"] is None and result["status"] == "awaiting_approval"


def test_a_call_is_cut_off_and_its_error_passed_on():
    with pytest.raises(retry.ModelTimeout):
        retry.within(lambda: time.sleep(HUNG), 0.05)
    with pytest.raises(KeyError):
        retry.within(lambda: {}["missing"], 1.0)
    assert retry.within(lambda: 1, None) == 1


def test_a_limited_result_does_not_count_as_a_full_one():
    scenario = {
        "expected_status": ["answered"],
        "required_hazards": [],
        "expects_work_order": False,
        "uses_history": False,
        "forbidden_text": [],
    }
    llm = Faulty(ScriptedLLM(_plan(), QUERIES, ANSWER, Verdicts()), hang={"drafter"})
    limited, full = _timed(llm)[1], _full()
    assert scenarios.check(scenario, limited)["full"] is False
    assert scenarios.check(scenario, full)["full"] is True
    runs = [
        {"checks": scenarios.check(scenario, r), "limited": r["limited"]} for r in (limited, full)
    ]
    summary = scenarios.summarise(runs)
    assert summary["limited"] == 1 and summary["task_success"] == 1
