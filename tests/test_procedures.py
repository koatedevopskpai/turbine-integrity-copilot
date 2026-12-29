from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROCEDURES_DIR = ROOT / "data" / "procedures"
REQUIRED_FIELDS = {
    "id",
    "version",
    "status",
    "effective_date",
    "superseded_by",
    "asset_model",
    "task_type",
    "title",
    "author",
    "approver",
    "mock",
    "change_note",
    "hazards",
    "required_steps",
}
STEP_FIELDS = {"step_id", "order", "kind", "hold_point", "text"}
EXPECTED_TASK_TYPES = {
    "converter_isolation",
    "igbt_module_replacement",
    "yaw_fault_investigation",
    "leading_edge_repair",
    "lightning_receptor_replacement",
    "blade_confined_space_entry",
}
HAZARDS = {"work_at_height", "confined_space", "electrical", "lone_working"}
TETHER_TASKS = {
    "yaw_fault_investigation",
    "leading_edge_repair",
    "lightning_receptor_replacement",
    "blade_confined_space_entry",
}


def load_procedures() -> tuple[list[Path], list[dict]]:
    files = sorted(PROCEDURES_DIR.glob("*.json"))
    return files, [json.loads(path.read_text(encoding="utf-8")) for path in files]


def test_schema_is_valid_and_records_are_mock():
    files, procedures = load_procedures()
    assert files and len(files) == len(procedures) >= 8
    for path, procedure in zip(files, procedures, strict=True):
        assert REQUIRED_FIELDS <= procedure.keys(), path.name
        assert procedure["mock"] is True, path.name
        assert procedure["title"].startswith("[MOCK]"), path.name
        assert "AI-drafted" in procedure["author"], path.name
        assert "fictional" in procedure["approver"].lower(), path.name
        assert procedure["status"] in {"approved", "superseded"}, path.name
        assert procedure["asset_model"] == "NW-MOCK-3000", path.name
        assert procedure["task_type"] in EXPECTED_TASK_TYPES, path.name
        assert isinstance(procedure["version"], str) and procedure["version"], path.name
        assert procedure["change_note"].strip(), path.name
        date.fromisoformat(procedure["effective_date"])
        assert set(procedure["hazards"]) <= HAZARDS, path.name
        assert len(procedure["hazards"]) == len(set(procedure["hazards"])), path.name
        assert isinstance(procedure["required_steps"], list) and procedure["required_steps"]
        for step in procedure["required_steps"]:
            assert STEP_FIELDS <= step.keys(), path.name
            assert step["kind"] in {"safety", "task"}, path.name
            assert isinstance(step["hold_point"], bool), path.name
            assert isinstance(step["order"], int), path.name
            assert step["text"].strip(), path.name


def test_step_ids_are_unique_and_orders_are_contiguous():
    _, procedures = load_procedures()
    for procedure in procedures:
        steps = procedure["required_steps"]
        assert [step["order"] for step in steps] == list(range(1, len(steps) + 1))
        ids = [step["step_id"] for step in steps]
        assert len(ids) == len(set(ids)), procedure["id"]
        assert all(step_id.strip() for step_id in ids), procedure["id"]


def test_exactly_one_approved_version_per_task_type():
    _, procedures = load_procedures()
    assert {p["task_type"] for p in procedures} == EXPECTED_TASK_TYPES
    for task_type in EXPECTED_TASK_TYPES:
        approved = [
            p for p in procedures if p["task_type"] == task_type and p["status"] == "approved"
        ]
        assert len(approved) == 1, (task_type, len(approved))
        assert approved[0]["superseded_by"] is None, task_type


def test_superseded_links_point_to_a_real_approved_version():
    _, procedures = load_procedures()
    by_id = {p["id"]: p for p in procedures}
    assert len(by_id) == len(procedures)
    superseded = [p for p in procedures if p["status"] == "superseded"]
    assert superseded
    for procedure in superseded:
        target_id = procedure["superseded_by"]
        assert isinstance(target_id, str) and target_id, procedure["id"]
        assert target_id in by_id, procedure["id"]
        target = by_id[target_id]
        assert target["status"] == "approved", procedure["id"]
        assert target["task_type"] == procedure["task_type"], procedure["id"]
        assert target["effective_date"] >= procedure["effective_date"], procedure["id"]


def test_every_procedure_has_a_safety_hold_point():
    _, procedures = load_procedures()
    for procedure in procedures:
        assert any(
            step["kind"] == "safety" and step["hold_point"] for step in procedure["required_steps"]
        ), procedure["id"]


def test_superseded_versions_differ_in_safety_relevant_steps():
    _, procedures = load_procedures()
    by_task: dict[str, list[dict]] = {}
    for procedure in procedures:
        by_task.setdefault(procedure["task_type"], []).append(procedure)

    changed = set()
    for task_type, versions in by_task.items():
        approved = next(p for p in versions if p["status"] == "approved")
        approved_safety = {
            (step["text"], step["hold_point"])
            for step in approved["required_steps"]
            if step["kind"] == "safety"
        }
        for old in versions:
            if old["status"] != "superseded":
                continue
            old_safety = {
                (step["text"], step["hold_point"])
                for step in old["required_steps"]
                if step["kind"] == "safety"
            }
            if old_safety != approved_safety:
                changed.add(task_type)

    assert {"converter_isolation", "blade_confined_space_entry"} <= changed


@pytest.mark.parametrize("forbidden", ["warranty", "newton", "torque"])
def test_procedures_do_not_contain_unanswerable_requested_values(forbidden):
    _, procedures = load_procedures()
    text = json.dumps(procedures).lower()
    assert forbidden not in text


def test_tether_equipment_is_inspected_and_tag_checked_before_use():
    _, procedures = load_procedures()
    for procedure in procedures:
        if procedure["task_type"] not in TETHER_TASKS:
            continue
        checks = [
            step
            for step in procedure["required_steps"]
            if step["kind"] == "safety"
            and step["hold_point"]
            and "tether" in step["text"].lower()
            and "visually inspect" in step["text"].lower()
            and "safety inspection tag" in step["text"].lower()
            and "in date" in step["text"].lower()
        ]
        assert checks, procedure["id"]


def test_confined_space_procedures_require_continuous_monitoring_and_recovery():
    _, procedures = load_procedures()
    confined = [p for p in procedures if p["task_type"] == "blade_confined_space_entry"]
    assert confined
    for procedure in confined:
        texts = " ".join(
            step["text"].lower() for step in procedure["required_steps"] if step["kind"] == "safety"
        )
        assert "continuous gas monitoring" in texts, procedure["id"]
        assert "throughout the confined-space entry" in texts, procedure["id"]
        assert "initiate recovery immediately" in texts, procedure["id"]
        assert "acceptable limits" in texts, procedure["id"]


def test_approved_confined_space_procedure_covers_both_gas_directions():
    _, procedures = load_procedures()
    approved = [
        p
        for p in procedures
        if p["task_type"] == "blade_confined_space_entry" and p["status"] == "approved"
    ]
    assert len(approved) == 1
    texts = " ".join(
        step["text"].lower() for step in approved[0]["required_steps"] if step["kind"] == "safety"
    )
    assert "oxygen too low or too high" in texts
    assert "flammable or toxic gas above its maximum" in texts
    assert "outside its acceptable limits" in texts
    assert "initiate recovery immediately" in texts
