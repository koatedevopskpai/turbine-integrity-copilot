from __future__ import annotations

import importlib.util

from turbine_integrity_copilot.config import REPO_ROOT

_SPEC = importlib.util.spec_from_file_location(
    "acceptance", REPO_ROOT / "scripts" / "run_procedure_acceptance.py"
)
acceptance = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(acceptance)


def _rows(*pairs):
    return [{"expected": e, "result": acceptance.verdict(e, s)} for e, s in pairs]


def test_each_outcome_has_one_verdict():
    assert [
        acceptance.verdict(*pair)
        for pair in [("a", "a"), ("a", "none"), ("a", "b"), ("none", "b"), ("none", None)]
    ] == ["Right", "Missed", "Wrong procedure", "Shown, none expected", "No result"]


def test_the_thresholds_are_applied_at_their_edges():
    good = [("a", "a")] * 44 + [("a", "none")] * 4 + [("none", "none")] * 11 + [("none", "a")]
    assert acceptance.summarise(_rows(*good))["passed"]
    assert not acceptance.summarise(_rows(*good[1:], ("a", "none")))["passed"]
    assert not acceptance.summarise(_rows(*good[:-2], ("none", None), ("none", "a")))["passed"]
    assert not acceptance.summarise(_rows(*good[1:], ("a", "b")))["passed"]


def test_development_targets_are_the_ones_the_sponsor_set():
    spec = importlib.util.spec_from_file_location(
        "development", REPO_ROOT / "scripts" / "run_procedure_dev.py"
    )
    development = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(development)
    meets = development.meets

    record = {
        "summary": {"wrong_shown": 0, "expected_shown": [46, 48], "none_correct": [11, 12]},
        "mean_cost_usd": 0.015,
        "p50_seconds": 10,
        "p95_seconds": 45,
    }
    assert all(meets("sixty", record).values())
    record["summary"]["expected_shown"] = [45, 48]
    record["summary"]["wrong_shown"] = 1
    record["p95_seconds"] = 46
    failed = {name for name, ok in meets("sixty", record).items() if not ok}
    assert failed == {"no_wrong", "shown", "slow_time"}
    record["summary"] = {"wrong_shown": 0, "expected_shown": [16, 17], "none_correct": [3, 3]}
    assert meets("twenty", record) == {"no_wrong": True, "shown": True, "declines": True}
