from __future__ import annotations

import json
from pathlib import Path

from field_ops_copilot.config import load_model_config
from field_ops_copilot.providers.fake import FakeProvider
from field_ops_copilot.smoke import describe_targets, run_smoke, write_evidence


def _fake_factory(_spec, _env, _timeout):
    return FakeProvider()


def test_run_smoke_with_fake_providers_returns_ok_results():
    config = load_model_config(load_env=False)
    env = {
        "GOOGLE_CLOUD_PROJECT": "test-project-123",
        "OPENAI_API_KEY": "sk-test-secret",
        "OPENAI_MODEL": "gpt-test",
        "DEEPSEEK_API_KEY": "ds-test-secret",
    }
    record = run_smoke(config, env=env, provider_factory=_fake_factory)
    assert record["step"] == "day1-model-smoke"
    assert record["summary"] == {"total": 6, "ok": 6, "skipped": 0, "error": 0}
    embedding = next(
        item for item in record["targets"] if item["target_id"] == "gemini-embedding-2"
    )
    assert embedding["dimensions"] == 768
    serialized = json.dumps(record)
    assert "test-project-123" not in serialized
    assert "sk-test-secret" not in serialized
    assert "ds-test-secret" not in serialized


def test_missing_credentials_are_skipped_without_network():
    config = load_model_config(load_env=False)
    env = {"OPENAI_MODEL": "gpt-test", "DEEPSEEK_MODEL": "deepseek-chat"}
    record = run_smoke(config, env=env)
    statuses = {item["target_id"]: item["status"] for item in record["targets"]}
    assert statuses["gemini-3.8-flash"] == "skipped"
    assert statuses["openai-text"] == "skipped"
    assert statuses["deepseek-judge"] == "skipped"
    assert record["summary"]["error"] == 0
    details = {item["target_id"]: item.get("detail", "") for item in record["targets"]}
    assert "GOOGLE_CLOUD_PROJECT" in details["gemini-3.8-flash"]
    assert "OPENAI_API_KEY" in details["openai-text"]
    assert "DEEPSEEK_API_KEY" in details["deepseek-judge"]


def test_skip_optional_only_runs_required_targets():
    config = load_model_config(load_env=False)
    env = {
        "GOOGLE_CLOUD_PROJECT": "test-project-123",
        "OPENAI_API_KEY": "sk-test-secret",
        "OPENAI_MODEL": "gpt-test",
        "DEEPSEEK_API_KEY": "ds-test-secret",
    }
    record = run_smoke(
        config,
        env=env,
        include_optional=False,
        provider_factory=_fake_factory,
    )
    ids = [item["target_id"] for item in record["targets"]]
    assert ids == [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-argon",
        "gemini-embedding-2",
    ]


def test_error_details_are_redacted():
    config = load_model_config(load_env=False)
    env = {
        "GOOGLE_CLOUD_PROJECT": "test-project-123",
        "OPENAI_API_KEY": "sk-test-secret",
        "OPENAI_MODEL": "gpt-test",
    }

    def factory(_spec, _env, _timeout):
        return FakeProvider(error=RuntimeError("failed for test-project-123 using sk-test-secret"))

    record = run_smoke(
        config,
        target_ids=["openai-text"],
        env=env,
        provider_factory=factory,
    )
    item = record["targets"][0]
    assert item["status"] == "error"
    assert "test-project-123" not in item["detail"]
    assert "sk-test-secret" not in item["detail"]
    assert "<redacted>" in item["detail"]


def test_write_evidence_and_describe_targets(tmp_path: Path):
    config = load_model_config(load_env=False)
    record = run_smoke(
        config,
        target_ids=["gemini-embedding-2"],
        env={},
        provider_factory=_fake_factory,
    )
    output = write_evidence(record, tmp_path / "evidence.json")
    assert output.exists()
    assert json.loads(output.read_text(encoding="utf-8"))["targets"][0]["dimensions"] == 768

    rows = describe_targets(config, env={"OPENAI_API_KEY": "secret", "OPENAI_MODEL": "gpt-test"})
    by_id = {row["id"]: row for row in rows}
    assert "set" in by_id["openai-text"]["credential"]
    assert "secret" not in json.dumps(rows)
    assert "missing" in by_id["gemini-3.8-flash"]["credential"]
