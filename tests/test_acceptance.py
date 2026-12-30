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
