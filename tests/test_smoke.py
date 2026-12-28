from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from turbine_integrity_copilot.config import load_model_config
from turbine_integrity_copilot.providers.fake import FakeProvider
from turbine_integrity_copilot.providers.gemini import GeminiVertexProvider
from turbine_integrity_copilot.smoke import describe_targets, run_smoke, write_evidence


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
    assert record["summary"] == {"total": 9, "ok": 9, "skipped": 0, "error": 0}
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
        "gemini-3.8-flash-vision",
        "gemini-4-argon-vision",
        "gemini-embedding-2-image",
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


def _gemini_with(*, values=None, text=""):
    """A GeminiVertexProvider with a stub client, so no network or credentials are needed."""
    from google.genai import types

    provider = GeminiVertexProvider.__new__(GeminiVertexProvider)
    provider._types = types
    provider._location = "eu"
    provider._client = SimpleNamespace(
        models=SimpleNamespace(
            embed_content=lambda **_: SimpleNamespace(embeddings=[SimpleNamespace(values=values)]),
            generate_content=lambda **_: SimpleNamespace(text=text, model_version="stub-001"),
        )
    )
    return provider


def test_embedding_with_wrong_dimension_fails():
    target = load_model_config(load_env=False).target("gemini-embedding-2")
    result = _gemini_with(values=[0.0] * 3072).smoke(target, "m")
    assert result.status == "error"
    assert "expected 768 dimensions, got 3072" in result.detail


def test_vision_requires_the_image_to_be_read():
    target = load_model_config(load_env=False).target("gemini-3.8-flash-vision")
    assert _gemini_with(text="I see no image").smoke(target, "m").status == "error"
    result = _gemini_with(text="Red").smoke(target, "m")
    assert (result.status, result.endpoint, result.reported_model) == ("ok", "eu", "stub-001")


def test_secret_straddling_the_truncation_limit_is_redacted():
    config = load_model_config(load_env=False)
    secret = "sk-test-secret-abcdefghij"
    env = {"OPENAI_API_KEY": secret, "OPENAI_MODEL": "gpt-test"}

    def factory(_spec, _env, _timeout):
        return FakeProvider(error=RuntimeError("x" * 490 + secret))

    record = run_smoke(config, target_ids=["openai-text"], env=env, provider_factory=factory)
    detail = record["targets"][0]["detail"]
    assert "sk-test" not in detail
    assert len(detail) <= 500
