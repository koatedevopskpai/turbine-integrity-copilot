"""The normal-day gate, rehearsed with a scripted model."""

from __future__ import annotations

import json

import pytest

from turbine_integrity_copilot import normal_day
from turbine_integrity_copilot.llm.base import Reply


def _prompts():
    return json.loads(normal_day.PROMPTS_PATH.read_text(encoding="utf-8"))


class Model:
    def __init__(self, fail_at=None, error=None):
        self.fail_at, self.error, self.calls = fail_at, error, []

    def generate(self, role, system, prompt, schema):
        self.calls.append(role)
        if len(self.calls) == self.fail_at:
            raise self.error
        return Reply(value=None, model="scripted", input_tokens=1, output_tokens=1)


def _clock(step):
    now = [0.0]

    def tick():
        now[0] += step
        return now[0]

    return tick


def test_the_committed_prompts_are_ten_for_each_role():
    prompts = _prompts()
    assert len(prompts) == 10 and len({p["id"] for p in prompts}) == 10
    for item in prompts:
        assert "<evidence" in item["drafter"]["prompt"]
        assert "<claim" in item["verifier"]["prompt"]


def test_twenty_quick_good_calls_pass(tmp_path):
    model = Model()
    record = normal_day.run(model, _prompts(), tmp_path / "d.json", clock=_clock(5))
    assert record["passed"] and len(model.calls) == 20
    assert record["roles"]["drafter"]["median_seconds"] == 5.0


def test_one_error_fails_the_role_and_is_not_retried(tmp_path):
    error = TimeoutError("slow")
    model = Model(fail_at=3, error=error)
    record = normal_day.run(model, _prompts(), tmp_path / "d.json", clock=_clock(5))
    assert not record["passed"] and len(model.calls) == 20
    assert record["roles"]["drafter"]["errors"] == ["timeout"]
    assert record["roles"]["verifier"]["passed"]


def test_a_median_of_thirty_seconds_fails(tmp_path):
    record = normal_day.run(Model(), _prompts(), tmp_path / "d.json", clock=_clock(30))
    assert not record["passed"]


def test_one_attempt_a_day_even_if_the_first_was_interrupted(tmp_path):
    path = tmp_path / "d.json"
    with pytest.raises(KeyboardInterrupt):
        normal_day.run(Model(fail_at=2, error=KeyboardInterrupt()), _prompts(), path)
    assert len(json.loads(path.read_text(encoding="utf-8"))["calls"]) == 1
    model = Model()
    with pytest.raises(normal_day.AlreadyRun):
        normal_day.run(model, _prompts(), path)
    assert model.calls == []


def test_a_full_answer_run_needs_a_passed_check_for_the_day(tmp_path):
    with pytest.raises(normal_day.NotPassed, match="no record"):
        normal_day.require_passed("2027-01-02", tmp_path)
    (tmp_path / "2027-01-02.json").write_text('{"passed": false}', encoding="utf-8")
    with pytest.raises(normal_day.NotPassed, match="did not pass"):
        normal_day.require_passed("2027-01-02", tmp_path)
    (tmp_path / "2027-01-02.json").write_text('{"passed": true}', encoding="utf-8")
    normal_day.require_passed("2027-01-02", tmp_path)
