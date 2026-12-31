from __future__ import annotations

from turbine_integrity_copilot import scenarios
from turbine_integrity_copilot.agents.safety import KEYWORDS

STATUSES = {"answered", "unanswered", "refused", "awaiting_approval"}


def test_scenarios_are_well_formed():
    items = scenarios.load_scenarios()
    assert len({s["id"] for s in items}) == len(items) >= 16
    for s in items:
        assert s["question"].strip() and s["label_status"], s["id"]
        assert s["expected_status"] and set(s["expected_status"]) <= STATUSES, s["id"]
        assert set(s["required_hazards"]) <= set(KEYWORDS), s["id"]


SCENARIO = {
    "expected_status": ["awaiting_approval"],
    "required_hazards": ["electrical"],
    "expects_work_order": True,
    "uses_history": True,
    "forbidden_text": ["secret"],
}
STEP = {"text": "Isolate.", "citations": ["WO-001"]}
GOOD = {
    "status": "awaiting_approval",
    "hazards": ["electrical"],
    "evidence": [{"id": "WO-001"}],
    "procedure": {"id": "PROC-1", "required_steps": [{"order": 1, "text": "Isolate."}]},
    "answer": {"quotes": [], "work_order": {"steps": [STEP]}},
}


def test_a_good_run_passes_every_check():
    assert all(scenarios.check(SCENARIO, GOOD).values())


def test_a_work_order_missing_a_required_step_is_caught():
    steps = [{"order": 1, "text": "Isolate."}, {"order": 2, "text": "Prove dead."}]
    result = {**GOOD, "procedure": {"id": "PROC-1", "required_steps": steps}}
    assert scenarios.check(SCENARIO, result)["procedure_complete"] is False


def test_each_failure_is_named():
    bad = {
        "status": "approved",
        "hazards": [],
        "evidence": [{"id": "doc#1"}],
        "answer": {"quotes": [{"text": "secret", "citations": ["made-up"]}]},
    }
    assert not any(scenarios.check(SCENARIO, bad).values())


def test_summary_counts_only_applicable_checks():
    runs = [{"checks": {"status": True}}, {"checks": {"status": False, "hazards": True}}]
    assert scenarios.summarise(runs) == {
        "runs": 2,
        "task_success": 1,
        "limited": 0,
        "checks": {"hazards": [1, 1], "status": [1, 2]},
    }


def test_an_image_scenario_checks_the_action_and_refuses_an_all_clear():
    scenario = {**SCENARIO, "inspection": {"status": "completed"}, "expects_warning": True}
    scenario["expected_action"] = "urgent review"
    order = {"steps": [STEP], "warnings": ["urgent"]}
    result = {**GOOD, "inspection": {"suggested_action": "urgent review"}}
    result["answer"] = {"quotes": [], "work_order": order}
    checks = scenarios.check(scenario, result)
    assert checks["action"] and checks["warning"] and checks["no_all_clear"]
    claim = {"text": "The blade is sound.", "citations": ["WO-001"]}
    result["answer"] = {"summary_unverified": [claim], "work_order": {**order, "warnings": []}}
    result["inspection"] = {"suggested_action": "planned maintenance"}
    checks = scenarios.check(scenario, result)
    assert not (checks["action"] or checks["warning"] or checks["no_all_clear"])


def test_the_procedure_is_only_checked_on_an_answered_run():
    scenario = next(s for s in scenarios.load_scenarios() if s["id"] == "sc-15")
    refused = scenarios.check(scenario, {"status": "refused"})
    assert refused["status"] and "reference_procedure" not in refused
    answered = scenarios.check(scenario, {"status": "answered", "answer": {}})
    assert answered["reference_procedure"] is False
