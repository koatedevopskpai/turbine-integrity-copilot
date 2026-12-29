"""The held-out format check names lines and fields, never values. Uses made-up scenarios."""

from __future__ import annotations

import json

from turbine_integrity_copilot.heldout import check_format

GOOD = {
    "id": "x-1",
    "question": "made up",
    "asset_id": None,
    "expected_status": ["answered"],
    "required_hazards": [],
    "expects_work_order": False,
    "task_type": None,
    "uses_history": False,
    "forbidden_text": [],
    "label_status": "reviewed",
}


def _check(*changes: dict):
    text = "\n".join(json.dumps(GOOD | c) for c in changes)
    return check_format(text, {"yaw_fault_investigation"})


def test_a_well_formed_scenario_passes_and_keeps_extra_fields():
    items, problems = _check({"category": "information"})
    assert problems == [] and items[0]["category"] == "information"


def test_problems_name_the_line_and_field_without_the_value():
    _, problems = _check(
        {},
        {"expected_status": ["SECRET"]},
        {"id": "x-3", "task_type": "SECRET"},
        {"id": "x-4", "inspection": {"status": "unusable"}},
    )
    assert [p.split(":")[0] for p in problems] == ["line 2", "line 3", "line 4"]
    assert "SECRET" not in " ".join(problems)


def test_duplicate_ids_and_bad_json_are_reported():
    assert _check({}, {})[1] == ["line 2: id: duplicate"]
    assert check_format("{", set())[1] == ["line 1: not valid JSON"]
