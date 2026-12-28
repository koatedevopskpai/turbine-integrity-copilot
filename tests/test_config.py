from __future__ import annotations

from pathlib import Path

import pytest

from turbine_integrity_copilot.config import load_model_config, resolve_model


def test_default_config_loads_expected_targets():
    config = load_model_config(load_env=False)
    ids = [target.id for target in config.targets]
    assert ids == [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-4-argon",
        "gemini-embedding-2",
        "gemini-3.8-flash-vision",
        "gemini-4-argon-vision",
        "gemini-embedding-2-image",
        "openai-text",
        "deepseek-judge",
    ]
    embedding = config.target("gemini-embedding-2")
    assert embedding.kind == "embedding"
    assert embedding.dimensions == 768
    assert config.target("deepseek-judge").optional is True
    assert config.target("deepseek-judge").default_model == "deepseek-chat"


def test_resolve_model_uses_explicit_then_env_then_default():
    config = load_model_config(load_env=False)
    assert resolve_model(config.target("gemini-3.8-flash"), {}) == "gemini-3.8-flash"
    assert resolve_model(config.target("openai-text"), {"OPENAI_MODEL": "gpt-test"}) == "gpt-test"
    assert resolve_model(config.target("openai-text"), {}) == ""
    assert resolve_model(config.target("deepseek-judge"), {}) == "deepseek-chat"
    assert (
        resolve_model(config.target("deepseek-judge"), {"DEEPSEEK_MODEL": "deepseek-reasoner"})
        == "deepseek-reasoner"
    )


def test_unknown_provider_in_config_is_rejected(tmp_path: Path):
    config_file = tmp_path / "bad.toml"
    config_file.write_text(
        '[[targets]]\nid = "x"\nprovider = "missing"\nrole = "test"\nkind = "text"\nmodel = "m"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="unknown provider"):
        load_model_config(config_file, load_env=False)
