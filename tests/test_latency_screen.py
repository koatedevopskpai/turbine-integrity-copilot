from __future__ import annotations

import importlib.util
import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from turbine_integrity_copilot import scenarios
from turbine_integrity_copilot.config import REPO_ROOT

JOB_QUESTIONS = {s["question"] for s in scenarios.load_scenarios() if s.get("task_type")}


class FakeGraph:
    """Pauses for confirmation when the question asks for a job."""

    def __init__(self, asked: list[str] | None = None) -> None:
        self._asked = [] if asked is None else asked

    def invoke(self, value, config):
        if isinstance(value, dict):
            self._asked.append(value["question"])
            if value["question"] in JOB_QUESTIONS:
                pause = {"options": ["x"], "suggested_task_type": "leading_edge_repair"}
                return {"__interrupt__": [SimpleNamespace(value=pause)]}
        return {"status": "answered", "trace": [], "tokens": 0}


def ticking(*times: float):
    values = iter(times)
    return lambda: next(values)


def test_a_question_is_one_stretch_and_a_job_is_two():
    args = ({}, "leading_edge_repair", nullcontext)
    _, suggested, stretches = scenarios.invoke_timed(
        FakeGraph(), {"question": "How?"}, *args, clock=ticking(0.0, 12.0)
    )
    assert suggested is None and stretches == [12.0]
    # The 100 s between the two stretches stands for the person deciding.
    _, suggested, stretches = scenarios.invoke_timed(
        FakeGraph(),
        {"question": "Raise a work order for the leading edge erosion on the blades"},
        *args,
        clock=ticking(0, 3, 103, 173),
    )
    assert suggested == "leading_edge_repair" and stretches == [3, 70]


def run(name, stretches, reason=None):
    return {"id": name, "stretches": stretches, "reason": reason}


def test_latency_is_structural_on_any_504_or_two_slow_requests():
    one_slow = [run("a", [3, 61]), run("b", [60])]
    assert scenarios.latency_screen(one_slow)["structural"] is False
    two_slow = [run("a", [3, 61]), run("b", [60.1])]
    assert scenarios.latency_screen(two_slow)["requests_over_limit"] == ["a", "b"]
    assert scenarios.latency_screen(two_slow)["structural"] is True
    timed_out = scenarios.latency_screen([run("a", [5], "drafter: ServerError 504")])
    assert timed_out["structural"] is True and timed_out["requests_with_504"] == ["a"]
    assert scenarios.latency_screen([run("a", [])])["requests_not_timed"] == ["a"]
    limited = scenarios.latency_screen([run("a", [5]) | {"limited": "verifier: 504"}])
    assert limited["structural"] is True and limited["requests_limited"] == ["a"]


def test_a_failed_request_stays_in_the_report_whatever_the_cause():
    broken = run("a", [2], "verifier: ValueError") | {"status": "failed"}
    crashed = run("b", []) | {"status": "crashed"}
    report = scenarios.latency_screen([broken, crashed, run("c", [2]), run("d", [2])])
    assert report["requests_failed"] == ["a", "b"] and report["failure_rate"] == 0.5


def test_the_screen_is_the_ten_requests_in_the_plan():
    by_id = {s["id"]: s for s in scenarios.load_scenarios()}
    chosen = [by_id[i] for i in scenarios.SCREEN_IDS]
    assert len(set(scenarios.SCREEN_IDS)) == 10
    assert scenarios.SCREEN_WARMUP in by_id and scenarios.SCREEN_WARMUP not in scenarios.SCREEN_IDS
    # Four ask for a job. sc-14 is an injection attempt that may also be refused.
    assert sum(bool(s.get("task_type")) for s in chosen) == 4
    plan = (REPO_ROOT / "docs" / "success-criteria.md").read_text(encoding="utf-8")
    assert all(f"`{i}`" in plan for i in scenarios.SCREEN_IDS)


@pytest.fixture
def runner(monkeypatch, tmp_path):
    """The real script, with the models and graph replaced and its files under tmp_path."""
    spec = importlib.util.spec_from_file_location(
        "run_scenarios", REPO_ROOT / "scripts" / "run_scenarios.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    asked: list[str] = []
    for folder in ("eval", "logs"):
        (tmp_path / folder).mkdir()
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "GeminiLLM", lambda **_: None)
    monkeypatch.setattr(module, "build_graph", lambda *a, **k: FakeGraph(asked))
    monkeypatch.setattr(module.observability, "configure", lambda *a, **k: None)
    return module, asked


def test_the_flag_runs_the_plan_and_will_not_overwrite(runner, monkeypatch, tmp_path):
    module, asked = runner
    argv = ["run_scenarios.py", "--latency-screen", "--tag", "screen"]
    monkeypatch.setattr(sys, "argv", argv)
    assert module.main() == 0
    saved = tmp_path / "eval" / "experiments" / "screen.json"
    report = json.loads(saved.read_text(encoding="utf-8"))
    # The warm-up is asked first and left out of the results.
    assert len(asked) == 11 and len(report["runs"]) == 10
    assert scenarios.SCREEN_WARMUP not in {r["id"] for r in report["runs"]}
    assert report["repeats"] == 1
    assert {r["id"] for r in report["runs"] if len(r["stretches"]) == 2} == {
        "sc-05",
        "sc-06",
        "sc-07",
        "sc-14",
    }
    assert report["latency_screen"]["structural"] is False
    with pytest.raises(SystemExit):
        module.main()
    assert len(asked) == 11
