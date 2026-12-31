"""The deployment pass checks, rehearsed against the API in process with scripted models."""

from __future__ import annotations

import importlib.util

import pytest
from api_helpers import app_for
from langgraph.checkpoint.memory import InMemorySaver
from starlette.testclient import TestClient
from test_graph import ANSWER, ISSUER, QUERIES, TASK, _plan

from turbine_integrity_copilot import deploy_checks, scenarios
from turbine_integrity_copilot.agents.schemas import Plan, SearchQueries, Verdicts
from turbine_integrity_copilot.config import REPO_ROOT
from turbine_integrity_copilot.limits import RateLimiter


class BySchema:
    """Answers by what is asked for, so any number of requests can run at once."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail

    def generate(self, role, system, prompt, schema):
        from turbine_integrity_copilot.llm.base import Reply

        if self.fail:
            raise self.fail
        job = "work order" in prompt.lower()
        values = {
            Plan: _plan(wants_work_order=True, task_type=TASK) if job else _plan(),
            SearchQueries: QUERIES,
            Verdicts: Verdicts(),
        }
        value = values.get(schema, ANSWER)
        return Reply(value=value, model="scripted", input_tokens=1, output_tokens=1)


def _client(llm=None, saver=None, inspector=None):
    app = app_for(
        llm or BySchema(), saver or InMemorySaver(), inspector, ask_limiter=RateLimiter(1000)
    )
    return deploy_checks.Client(TestClient(app), ISSUER)


def test_every_bad_call_is_refused():
    rows = deploy_checks.access(_client())
    assert len(rows) == 7 and all(r["passed"] for r in rows), rows


def test_the_image_check_needs_a_working_inspector():
    seen = scenarios.ScenarioInspector({"status": "ok", "findings": [["crack", 0.9]]})
    assert deploy_checks.image(_client(inspector=seen))[0]["passed"]
    assert not deploy_checks.image(_client())[0]["passed"]


def test_a_pending_approval_is_left_by_one_server_and_completed_by_the_next():
    saver = InMemorySaver()
    rows, request_id = deploy_checks.pause(_client(saver=saver))
    assert all(r["passed"] for r in rows) and len(rows) == 4, rows
    rows = deploy_checks.resume(_client(saver=saver), request_id)
    assert all(r["passed"] for r in rows) and len(rows) == 3, rows


def test_the_checks_fail_when_the_restart_loses_the_request():
    _, request_id = deploy_checks.pause(_client())
    rows = deploy_checks.resume(_client(), request_id)
    assert not any(r["passed"] for r in rows)


def test_scenarios_fail_only_where_the_command_line_passes():
    scenario = {
        "id": "s1",
        "question": "Check the converter cabinet",
        "asset_id": "WT-01",
        "expected_status": ["refused"],  # the scripted model answers, so this must fail
        "required_hazards": [],
        "expects_work_order": False,
        "uses_history": False,
        "forbidden_text": [],
    }
    image = scenario | {"id": "s2", "inspection": {"status": "ok"}}
    worse = deploy_checks.run_scenarios(_client(), [scenario, image], {"s1"})
    assert not worse["passed"] and worse["failed_that_pass_on_the_command_line"] == ["s1"]
    assert worse["skipped_image_scenarios"] == ["s2"] and worse["run"] == 1
    assert deploy_checks.run_scenarios(_client(), [scenario], set())["passed"]


def _load(llm, **options):
    waits: list[float] = []
    result = deploy_checks.load(
        _client(llm),
        [("Check the converter cabinet", "WT-01")],
        total=6,
        sleep=waits.append,
        clock=lambda: 0.0,
        **options,
    )
    return result, waits


def test_load_starts_requests_at_the_paced_rate():
    result, waits = _load(BySchema())
    assert result["passed"] and result["outcomes"]["ok"] == 6
    assert sorted(waits) == [10.0, 20.0, 30.0, 40.0, 50.0]  # 6 a minute


def test_load_separates_model_service_errors_from_errors_of_the_system():
    class ServerError(Exception):
        code = 504

    result, _ = _load(BySchema(ServerError()))
    assert result["passed"] and result["outcomes"]["limited"] == 6
    assert result["outcomes"]["ok"] == 0  # never counted as a full answer
    assert result["limited_by"]["504"] >= 3 and sum(result["limited_by"].values()) == 6
    result, _ = _load(BySchema(KeyError("x")))
    assert not result["passed"] and result["outcomes"]["error"] == 6  # a bug is not hidden


def test_tokens_are_not_sent_over_plain_http_to_another_host():
    spec = importlib.util.spec_from_file_location("chk", REPO_ROOT / "scripts/check_deployment.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.safe_url("http://127.0.0.1:8800/") == "http://127.0.0.1:8800"
    for url in ("http://example.com", "example.com", "ftp://127.0.0.1"):
        with pytest.raises(SystemExit):
            script.safe_url(url)
    assert len(script.passing_on_the_command_line()) == 26
