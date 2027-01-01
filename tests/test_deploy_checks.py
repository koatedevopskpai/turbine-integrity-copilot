"""The deployment pass checks, rehearsed against the API in process with scripted models."""

from __future__ import annotations

import importlib.util

import pytest
from api_helpers import app_for
from langgraph.checkpoint.memory import InMemorySaver
from starlette.testclient import TestClient
from test_graph import ANSWER, ISSUER, QUERIES, TASK, _plan

from turbine_integrity_copilot import deploy_checks, loadtest, scenarios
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


ITEM = {
    "id": "s1",
    "question": "Check the converter cabinet",
    "asset_id": "WT-01",
    "expected_status": ["answered"],
}


def _load(llm, total=100, **options):
    waits: list[float] = []
    result = loadtest.deployed(
        _client(llm),
        "questions",
        [ITEM],
        total=total,
        workers=1,
        sleep=waits.append,
        clock=lambda: 0.0,
        **options,
    )
    return result, waits


def test_load_starts_requests_at_the_paced_rate_and_needs_the_full_number():
    result, waits = _load(BySchema(), total=6)
    assert result["outcomes"]["full"] == 6 and not result["passed"]  # too few to judge
    assert not result["enough_requests"] and "skipped_by_a_breaker" not in result
    assert sorted(waits) == [10.0, 20.0, 30.0, 40.0, 50.0]  # 6 a minute
    assert _load(BySchema())[0]["passed"]


def test_a_limit_caused_by_the_service_passes_and_one_caused_by_us_does_not():
    class ServerError(Exception):
        code = 504

    result, _ = _load(BySchema(ServerError()))
    assert result["passed"], result
    assert result["outcomes"]["limited"] == 100 and result["outcomes"]["full"] == 0
    result, _ = _load(BySchema(KeyError("x")))
    assert not result["passed"]  # a bug is not hidden
    assert result["faults_of_this_system"] and result["outcomes"]["limited"] == 100


def test_tokens_are_not_sent_over_plain_http_to_another_host():
    spec = importlib.util.spec_from_file_location("chk", REPO_ROOT / "scripts/check_deployment.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.safe_url("http://127.0.0.1:8800/") == "http://127.0.0.1:8800"
    for url in ("http://example.com", "example.com", "ftp://127.0.0.1"):
        with pytest.raises(SystemExit):
            script.safe_url(url)
    assert len(script.passing_on_the_command_line()) == 26


def test_the_job_load_confirms_and_approves_as_two_people():
    result = loadtest.deployed(
        _client(BySchema()),
        "jobs",
        [ITEM | {"task_type": TASK}],
        total=3,
        workers=1,
        interval=0,
    )
    assert result["outcomes"]["full"] == 3 and all(
        all(r["checks"].values()) for r in result["runs"]
    )
    assert not result["passed"]  # 30 are needed


def test_the_script_records_a_load_once_and_leaves_job_requests_out(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("chk2", REPO_ROOT / "scripts/check_deployment.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    (tmp_path / ".auth").mkdir()
    (tmp_path / ".auth" / "dev_key.pem").write_bytes(ISSUER.private_pem())
    monkeypatch.setattr(script, "ROOT", tmp_path)
    monkeypatch.setattr(script, "EVIDENCE", tmp_path / "evidence")
    asked = {}

    def stub(client, kind, items, *, total):
        asked.update(kind=kind, ids={s["id"] for s in items}, total=total)
        return {"passed": True, "full_share": 0.92}

    monkeypatch.setattr(loadtest, "deployed", stub)
    monkeypatch.setattr("sys.argv", ["x", "load", "--url", "http://127.0.0.1:1"])
    assert script.main() == 0
    assert asked["total"] == 100 and not asked["ids"] & loadtest.JOB_REQUESTS
    (saved,) = (tmp_path / "evidence").glob("checks-*.json")
    assert '"full_target_met": true' in saved.read_text("utf-8")
    assert '"normal_day_check_passed"' in saved.read_text("utf-8")
    with pytest.raises(SystemExit):
        script.main()  # the first result stands
