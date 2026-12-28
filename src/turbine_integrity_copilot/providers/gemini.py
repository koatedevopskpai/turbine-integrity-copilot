from __future__ import annotations

import time

from turbine_integrity_copilot.config import TargetSpec

from .base import ProviderAdapter, SmokeResult, elapsed_ms, failed
from .probe import solid_png


class GeminiVertexProvider(ProviderAdapter):
    """Vertex Gemini adapter using Application Default Credentials (no API key)."""

    name = "vertex"

    def __init__(self, *, project: str, location: str, timeout: float = 30.0) -> None:
        from google import genai
        from google.genai import types

        self._types = types
        self._location = location
        self._client = genai.Client(
            vertexai=True,
            project=project,
            location=location,
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
        )

    def smoke(self, target: TargetSpec, model: str, timeout: float = 30.0) -> SmokeResult:
        started = time.perf_counter()
        try:
            if target.kind in ("embedding", "image_embedding"):
                fields = self._embed(target, model)
            elif target.kind in ("text", "vision"):
                fields = self._generate(target, model)
            else:
                raise ValueError(f"unsupported target kind: {target.kind!r}")
        except Exception as exc:  # noqa: BLE001 - smoke runner records redacted error details
            return failed(target, model, exc, started)
        return SmokeResult(
            target_id=target.id,
            provider=target.provider,
            model=model,
            kind=target.kind,
            role=target.role,
            status="ok",
            latency_ms=elapsed_ms(started),
            endpoint=self._location,
            **fields,
        )

    def _image_part(self):
        return self._types.Part.from_bytes(data=solid_png(), mime_type="image/png")

    def _embed(self, target: TargetSpec, model: str) -> dict:
        expected = target.dimensions or 768
        is_image = target.kind == "image_embedding"
        response = self._client.models.embed_content(
            model=model,
            contents=self._image_part() if is_image else "wind turbine blade inspection",
            config=self._types.EmbedContentConfig(output_dimensionality=expected),
        )
        embeddings = response.embeddings or []
        actual = len(embeddings[0].values) if embeddings and embeddings[0].values else 0
        if actual != expected:
            raise RuntimeError(f"expected {expected} dimensions, got {actual}")
        return {"dimensions": actual}

    def _generate(self, target: TargetSpec, model: str) -> dict:
        if target.kind == "vision":
            contents = [self._image_part(), "What colour fills this image? Reply with one word."]
            expected = "red"
        else:
            contents = "Reply with the single word: ok"
            expected = ""
        response = self._client.models.generate_content(
            model=model,
            contents=contents,
            config=self._types.GenerateContentConfig(
                # Thinking tokens count against max_output_tokens; keep enough budget for them.
                max_output_tokens=1024,
                temperature=0.0,
            ),
        )
        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise RuntimeError("model returned no text")
        if expected not in text.lower():
            raise RuntimeError(f"expected {expected!r} in the answer, got {text[:80]!r}")
        return {
            "output_chars": len(text),
            "reported_model": getattr(response, "model_version", None),
        }
