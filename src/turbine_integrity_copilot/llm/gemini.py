from __future__ import annotations

import os

from turbine_integrity_copilot.config import load_model_config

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
    """A Vertex client with a timeout and bounded retries."""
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
        # The drafter can exceed 60 s. Retries with backoff cover rate limits and server faults.
        http_options=types.HttpOptions(
            timeout=int(timeout * 1000),
            retry_options=types.HttpRetryOptions(
                attempts=4, initial_delay=2.0, http_status_codes=[429, 500, 502, 503]
            ),
        ),
    )


class GeminiLLM:
    _thinking: dict[str, str | None] = THINKING

    def __init__(
        self, timeout: float = 180.0, thinking: dict[str, str | None] | None = None
    ) -> None:
        """`thinking` overrides THINKING by role; None for a role means the model's default."""
        from google.genai import types

        self._types = types
        self._thinking = {**THINKING, **(thinking or {})}
        self._config = load_model_config()
        self._client = vertex_client(timeout)

    def generate(self, role: str, system: str, prompt: str, schema: type[Schema]) -> Reply[Schema]:
        model = self._config.target(ROLE_TARGETS[role]).model
        response = self._client.models.generate_content(
            model=model,
            contents=prompt,
            config=self._types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.0,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                thinking_config=self._thinking_config(role),
            ),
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

    def _thinking_config(self, role: str):
        level = self._thinking.get(role)
        return self._types.ThinkingConfig(thinking_level=level.upper()) if level else None
