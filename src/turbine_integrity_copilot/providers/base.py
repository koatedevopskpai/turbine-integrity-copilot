from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass

from turbine_integrity_copilot.config import TargetSpec


@dataclass(frozen=True)
class SmokeResult:
    target_id: str
    provider: str
    model: str
    kind: str
    role: str
    status: str  # ok | skipped | error
    latency_ms: float | None = None
    detail: str | None = None
    error_type: str | None = None
    output_chars: int | None = None
    dimensions: int | None = None
    endpoint: str | None = None
    reported_model: str | None = None

    def to_dict(self) -> dict:
        return {key: value for key, value in asdict(self).items() if value is not None}


class ProviderAdapter(ABC):
    """Minimal provider contract used by the Day 1 smoke runner."""

    name: str

    @abstractmethod
    def smoke(self, target: TargetSpec, model: str, timeout: float = 30.0) -> SmokeResult:
        raise NotImplementedError


def elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def skipped(target: TargetSpec, model: str, detail: str) -> SmokeResult:
    return SmokeResult(
        target_id=target.id,
        provider=target.provider,
        model=model,
        kind=target.kind,
        role=target.role,
        status="skipped",
        detail=detail,
    )


def failed(target: TargetSpec, model: str, exc: Exception, started: float) -> SmokeResult:
    return SmokeResult(
        target_id=target.id,
        provider=target.provider,
        model=model,
        kind=target.kind,
        role=target.role,
        status="error",
        latency_ms=elapsed_ms(started),
        error_type=type(exc).__name__,
        detail=str(exc),
    )
