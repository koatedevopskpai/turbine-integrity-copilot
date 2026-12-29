from __future__ import annotations

from datetime import date
from typing import get_args

from turbine_integrity_copilot import procedures
from turbine_integrity_copilot.agents.schemas import TaskType


def test_model_task_types_match_the_procedure_files():
    assert sorted(get_args(TaskType)) == procedures.task_types()


def test_only_the_approved_version_is_returned():
    for task in procedures.task_types():
        found = procedures.approved(task, "WT-01")
        assert found.status == "approved" and found.mock, task
    assert procedures.approved("converter_isolation", "WT-02").version == "2.0"


def test_a_version_not_yet_in_force_is_not_used():
    assert procedures.approved("converter_isolation", "WT-01", date(2026, 10, 1)) is None


def test_unknown_task_or_asset_gives_nothing():
    assert procedures.approved("pitch_bearing_replacement", "WT-01") is None
    assert procedures.approved("converter_isolation", "XX-99") is None
