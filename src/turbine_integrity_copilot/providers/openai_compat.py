from __future__ import annotations

import time

from turbine_integrity_copilot.config import TargetSpec

from .base import ProviderAdapter, SmokeResult, elapsed_ms, failed


class OpenAICompatibleProvider(ProviderAdapter):
    """OpenAI-compatible chat provider (OpenAI, DeepSeek, or another compatible endpoint)."""

    name = "openai_compatible"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        target_provider: str,
        timeout: float = 30.0,
    ) -> None:
        from openai import OpenAI

        self.name = target_provider
        self._base_url = base_url
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=0,
        )

    def _chat(self, model: str, *, use_completion_tokens: bool = False) -> tuple:
        kwargs: dict = {
            "model": model,
            "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
            "temperature": 0.0,
        }
        if use_completion_tokens:
            kwargs["max_completion_tokens"] = 16
        else:
            kwargs["max_tokens"] = 16
        response = self._client.chat.completions.create(**kwargs)
        message = response.choices[0].message
        return (message.content or "").strip(), response.model

    def smoke(self, target: TargetSpec, model: str, timeout: float = 30.0) -> SmokeResult:
        started = time.perf_counter()
        try:
            try:
                text, reported = self._chat(model)
            except Exception as exc:  # noqa: BLE001
                if "max_tokens" not in str(exc):
                    raise
                text, reported = self._chat(model, use_completion_tokens=True)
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
                endpoint=self._base_url,
                reported_model=reported,
            )
        except Exception as exc:  # noqa: BLE001 - smoke runner records redacted error details
            return failed(target, model, exc, started)
