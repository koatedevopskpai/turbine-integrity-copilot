"""The vision model adapter records every call, including failures, without content."""

from __future__ import annotations

import json
import logging
from threading import Lock

import pytest
from google.genai import types

from turbine_integrity_copilot.llm.base import OutputTruncated
from turbine_integrity_copilot.vision.model import GeminiVision

EVENTS = "turbine_integrity_copilot.events"
OK = '{"image_usable": true, "findings": []}'


def _model(reply) -> GeminiVision:
    def generate_content(**_kwargs):
        if isinstance(reply, Exception):
            raise reply
        return reply

    model = GeminiVision.__new__(GeminiVision)
    model._types, model.name, model._lock = types, "gemini-3.8-flash", Lock()
    model.input_tokens = model.output_tokens = 0
    models = type("M", (), {"generate_content": staticmethod(generate_content)})()
    model._client = type("C", (), {"models": models})()
    return model


def _response(text: str, finish=types.FinishReason.STOP):
    usage = types.GenerateContentResponseUsageMetadata(
        prompt_token_count=100, candidates_token_count=20, thoughts_token_count=300
    )
    fields = {"text": text, "usage_metadata": usage, "candidates": None}
    fields["candidates"] = [types.Candidate(finish_reason=finish)]
    return type("R", (), fields)()


def _calls(caplog) -> list[dict]:
    records = [json.loads(r.getMessage()) for r in caplog.records if r.name == EVENTS]
    return [r for r in records if r["event"] == "llm_call"]


def test_a_successful_call_records_tokens_reasoning_and_cost(caplog):
    with caplog.at_level(logging.INFO):
        _model(_response(OK)).inspect(b"jpeg", ["crack"])
    (call,) = _calls(caplog)
    assert (call["status"], call["model"]) == ("ok", "gemini-3.8-flash")
    assert (call["output_tokens"], call["reasoning_tokens"]) == (320, 300)
    assert call["cost_usd"] > 0 and call["ms"] >= 0


@pytest.mark.parametrize(
    ("reply", "error", "name"),
    [
        (RuntimeError("secret path"), RuntimeError, "RuntimeError"),
        (_response('{"image_us', types.FinishReason.MAX_TOKENS), OutputTruncated, None),
        (_response("not json"), ValueError, "ValidationError"),
    ],
)
def test_a_failed_call_is_recorded_once_without_the_message(caplog, reply, error, name):
    with caplog.at_level(logging.INFO), pytest.raises(error):
        _model(reply).inspect(b"jpeg", ["crack"])
    (call,) = _calls(caplog)
    assert (call["status"], call["model"]) == ("error", "gemini-3.8-flash")
    assert call["error"] == (name or "OutputTruncated")
    assert "secret" not in caplog.text
