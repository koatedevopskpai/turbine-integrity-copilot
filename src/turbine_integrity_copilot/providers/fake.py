from __future__ import annotations

import time

from turbine_integrity_copilot.config import TargetSpec

from .base import ProviderAdapter, SmokeResult, elapsed_ms


class FakeProvider(ProviderAdapter):
    """Deterministic offline provider used by tests and CI."""

    name = "fake"

    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error

    def smoke(self, target: TargetSpec, model: str, timeout: float = 30.0) -> SmokeResult:
        started = time.perf_counter()
        if self._error is not None:
            return SmokeResult(
                target_id=target.id,
                provider=target.provider,
                model=model,
                kind=target.kind,
                role=target.role,
                status="error",
                latency_ms=elapsed_ms(started),
                error_type=type(self._error).__name__,
                detail=str(self._error),
            )
        if target.kind == "embedding":
            return SmokeResult(
                target_id=target.id,
                provider=target.provider,
                model=model,
                kind=target.kind,
                role=target.role,
                status="ok",
                latency_ms=elapsed_ms(started),
                dimensions=target.dimensions or 768,
            )
        return SmokeResult(
            target_id=target.id,
            provider=target.provider,
            model=model,
            kind=target.kind,
            role=target.role,
            status="ok",
            latency_ms=elapsed_ms(started),
            output_chars=2,
        )
