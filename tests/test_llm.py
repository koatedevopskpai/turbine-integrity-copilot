from __future__ import annotations

import pytest
from google.genai import types
from pydantic import ValidationError

from turbine_integrity_copilot.agents.schemas import Plan
from turbine_integrity_copilot.config import load_model_config
from turbine_integrity_copilot.llm.gemini import GeminiLLM


class _FakeModels:
    def __init__(self, text: str) -> None:
        self._text = text

    def generate_content(self, **_kwargs):
        return type(
            "Response",
            (),
            {"text": self._text, "usage_metadata": None, "model_version": "fake"},
        )()


class _FakeClient:
    def __init__(self, text: str) -> None:
        self.models = _FakeModels(text)


def test_gemini_adapter_rejects_malformed_structured_output():
    llm = GeminiLLM.__new__(GeminiLLM)
    llm._types = types
    llm._config = load_model_config(load_env=False)
    llm._client = _FakeClient("not valid json")

    with pytest.raises(ValidationError):
        llm.generate("supervisor", "system", "prompt", Plan)


def test_reasoning_is_capped_only_for_the_named_role():
    adapter = GeminiLLM.__new__(GeminiLLM)
    adapter._types, adapter._thinking = types, {"drafter": "low"}

    assert adapter._thinking_config("drafter").thinking_level == types.ThinkingLevel.LOW
    assert adapter._thinking_config("verifier") is None


def test_the_drafter_reasons_less_by_default():
    llm = GeminiLLM.__new__(GeminiLLM)
    llm._types = types
    assert llm._thinking_config("drafter").thinking_level == types.ThinkingLevel.LOW
    assert llm._thinking_config("verifier") is None
