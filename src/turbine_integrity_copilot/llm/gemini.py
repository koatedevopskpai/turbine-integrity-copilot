from __future__ import annotations

import os

from turbine_integrity_copilot.config import load_model_config

from . import retry
from .base import OutputTruncated, Reply, Schema

# Reasoning tokens count against this. At 8192 the drafter used about 7,900 on reasoning and
# its answer was cut off.
MAX_OUTPUT_TOKENS = 32_768


def check_complete(response) -> None:
    """Raise OutputTruncated if the model stopped at its output limit."""
    candidates = getattr(response, "candidates", None)
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    if getattr(reason, "name", reason) == "MAX_TOKENS":
        usage = response.usage_metadata
        used = (
            (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0) if usage else 0
        )
        raise OutputTruncated("MAX_TOKENS", used)


# Workflow role -> model target in config/models.toml.
ROLE_TARGETS = {
    "supervisor": "gemini-3.5-flash-lite",
    "retrieval": "gemini-3.5-flash-lite",
    "verifier": "gemini-3.8-flash",  # ADR-014
    "drafter": "gemini-3.8-flash",
}


# Reasoning caps by role. None are set: low reasoning for the drafter was tried and not adopted
# (ADR-028). A role that is not listed uses the model's own default.
THINKING: dict[str, str] = {}


def vertex_client(timeout: float):
    """A Vertex client with a timeout and no retries of its own."""
    from google import genai
    from google.genai import types

    provider = load_model_config().providers["vertex"]
    project = os.environ.get(provider.project_env or "", "").strip()
    if not project:
        raise RuntimeError(f"{provider.project_env} is not set")
    location = os.environ.get(provider.location_env or "", "").strip()
    return genai.Client(
        vertexai=True,
        project=project,
        location=location or provider.default_location,
        # One attempt: llm.retry retries, where each attempt is logged.
        http_options=types.HttpOptions(timeout=int(timeout * 1000)),
    )


class GeminiLLM:
    _thinking: dict[str, str | None] = THINKING
    _attempts: int = retry.ATTEMPTS

    def __init__(
        self,
        timeout: float = 180.0,
        thinking: dict[str, str | None] | None = None,
        client=None,
        attempts: int = retry.ATTEMPTS,
    ) -> None:
        """`thinking` overrides THINKING by role; None for a role means the model's default."""
        from google.genai import types

        self._types = types
        self._attempts = attempts
        self._thinking = {**THINKING, **(thinking or {})}
        self._config = load_model_config()
        self._client = client or vertex_client(timeout)

    def generate(self, role: str, system: str, prompt: str, schema: type[Schema]) -> Reply[Schema]:
        model = self._config.target(ROLE_TARGETS[role]).model
        config = self._types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.0,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            thinking_config=self._thinking_config(role),
            http_options=self._call_options(),
        )
        response = retry.call(
            lambda: self._client.models.generate_content(
                model=model, contents=prompt, config=config
            ),
            role=role,
            model=model,
            attempts=self._attempts,
        )
        check_complete(response)
        if not response.text:
            raise RuntimeError("model returned no output")
        usage = response.usage_metadata
        return Reply(
            value=schema.model_validate_json(response.text),
            model=response.model_version or model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))
            if usage
            else 0,
            reasoning_tokens=(usage.thoughts_token_count or 0) if usage else 0,
        )

    def _call_options(self):
        """Give the service the time this request has left. It refuses less than 10 s."""
        left = retry.time_left()
        if left is None:
            return None
        return self._types.HttpOptions(timeout=int(max(10.0, left) * 1000))

    def _thinking_config(self, role: str):
        level = self._thinking.get(role)
        return self._types.ThinkingConfig(thinking_level=level.upper()) if level else None
