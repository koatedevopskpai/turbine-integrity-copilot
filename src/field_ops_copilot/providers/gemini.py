from __future__ import annotations

import time

from field_ops_copilot.config import TargetSpec

from .base import ProviderAdapter, SmokeResult, elapsed_ms, failed


class GeminiVertexProvider(ProviderAdapter):
    """Vertex Gemini adapter using Application Default Credentials (no API key)."""

    name = "vertex"

    def __init__(self, *, project: str, location: str, timeout: float = 30.0) -> None:
        from google import genai
        from google.genai import types

        self._types = types
        self._client = genai.Client(
            vertexai=True,
            project=project,
            location=location,
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
        )

    def smoke(self, target: TargetSpec, model: str, timeout: float = 30.0) -> SmokeResult:
        started = time.perf_counter()
        try:
            if target.kind == "embedding":
                response = self._client.models.embed_content(
                    model=model,
                    contents="wind turbine blade inspection",
                    config=self._types.EmbedContentConfig(
                        output_dimensionality=target.dimensions or 768,
                    ),
                )
                embeddings = response.embeddings or []
                dimensions = len(embeddings[0].values) if embeddings and embeddings[0].values else 0
                if dimensions == 0:
                    raise RuntimeError("embedding response contained no values")
                return SmokeResult(
                    target_id=target.id,
                    provider=target.provider,
                    model=model,
                    kind=target.kind,
                    role=target.role,
                    status="ok",
                    latency_ms=elapsed_ms(started),
                    dimensions=dimensions,
                )

            response = self._client.models.generate_content(
                model=model,
                contents="Reply with the single word: ok",
                config=self._types.GenerateContentConfig(
                    # Thinking tokens count against max_output_tokens; keep enough budget for them.
                    max_output_tokens=1024,
                    temperature=0.0,
                ),
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise RuntimeError("model returned no text")
            return SmokeResult(
                target_id=target.id,
                provider=target.provider,
                model=model,
                kind=target.kind,
                role=target.role,
                status="ok",
                latency_ms=elapsed_ms(started),
                output_chars=len(text),
            )
        except Exception as exc:  # noqa: BLE001 - smoke runner records redacted error details
            return failed(target, model, exc, started)
