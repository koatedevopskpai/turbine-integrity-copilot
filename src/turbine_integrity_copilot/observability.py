"""One trace ID per request, JSON event lines, and OpenTelemetry spans and metrics.

Callers pass metadata only: never questions, evidence, names or tokens. Nothing is exported
unless OTEL_EXPORTER_OTLP_ENDPOINT is set; until then spans and metrics are no-ops.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

from opentelemetry import metrics, trace
from opentelemetry.context import Context
from opentelemetry.propagate import extract, inject

log = logging.getLogger("turbine_integrity_copilot.events")
TRACE: ContextVar[str | None] = ContextVar("trace_id", default=None)

_tracer = trace.get_tracer("turbine_integrity_copilot")
_meter = metrics.get_meter("turbine_integrity_copilot")
_SECONDS = [0.1, 0.5, 1, 2, 5, 10, 20, 30, 60, 120]
_node_time = _meter.create_histogram(
    "tic.node.duration", unit="s", explicit_bucket_boundaries_advisory=_SECONDS
)
_llm_time = _meter.create_histogram(
    "tic.llm.duration", unit="s", explicit_bucket_boundaries_advisory=_SECONDS
)
_tokens = _meter.create_counter("tic.llm.tokens")
_cost = _meter.create_counter("tic.llm.cost_usd")
_outcomes = _meter.create_counter("tic.outcomes")
_attempts = _meter.create_counter("tic.llm.attempts")
_breaker = _meter.create_counter("tic.llm.breaker")
_limited = _meter.create_counter("tic.limited")


def valid_trace_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def use_trace_id(value: object = None) -> str:
    """Adopt a well-formed ID, else the open span's, else make one."""
    if not valid_trace_id(value):
        current = trace.get_current_span().get_span_context()
        value = f"{current.trace_id:032x}" if current.is_valid else uuid.uuid4().hex
    TRACE.set(value)
    return value


def _parent() -> Context | None:
    """Join a span to the request's trace when no span of that trace is open."""
    trace_id = TRACE.get()
    current = trace.get_current_span().get_span_context()
    if not trace_id or (current.is_valid and current.trace_id == int(trace_id, 16)):
        return None
    remote = trace.SpanContext(
        int(trace_id, 16),
        secrets.randbits(64) or 1,
        is_remote=True,
        trace_flags=trace.TraceFlags(trace.TraceFlags.SAMPLED),
    )
    return trace.set_span_in_context(trace.NonRecordingSpan(remote))


@contextmanager
def span(name: str, *, root: bool = False, carrier: str | None = None) -> Iterator[None]:
    """One span. Exception messages are never recorded: they may hold request details.

    `carrier` is a W3C traceparent from a calling service; `root` starts a new trace.
    """
    if root:
        context = Context()
    elif carrier:
        context = extract({"traceparent": carrier})
    else:
        context = _parent()
    with _tracer.start_as_current_span(
        name, context=context, record_exception=False, set_status_on_exception=False
    ):
        yield


def traceparent() -> str | None:
    """The open span, to send to another service."""
    carrier: dict[str, str] = {}
    inject(carrier)
    return carrier.get("traceparent")


def _measure(name: str, fields: dict) -> None:
    seconds = fields.get("ms", 0) / 1000
    if name == "node":
        _node_time.record(seconds, {"node": fields["node"], "status": fields["status"]})
        outcome = "failed" if fields["status"] == "error" else fields.get("outcome")
        # "running" is the state between steps, not a result.
        if outcome and outcome != "running":
            _outcomes.add(1, {"outcome": outcome})
    elif name == "limited_result":
        step, _, cause = str(fields["reason"]).partition(": ")
        _limited.add(1, {"step": step, "cause": cause})
    elif name == "breaker":
        _breaker.add(1, {"role": fields["role"], "state": fields["state"]})
    elif name == "model_attempt":
        _attempts.add(1, {"role": fields["role"], "status": fields["status"]})
    elif name == "llm_call":
        role = {"role": fields["role"]}
        if "ms" in fields:
            _llm_time.record(seconds, role | {"status": fields["status"]})
        # Logged output includes reasoning; the metric keeps them apart.
        reasoning = fields.get("reasoning_tokens") or 0
        counts = {
            "input": fields.get("input_tokens") or 0,
            "output": (fields.get("output_tokens") or 0) - reasoning,
            "reasoning": reasoning,
        }
        for direction, count in counts.items():
            if count > 0:
                _tokens.add(count, role | {"direction": direction})
        if fields.get("cost_usd"):
            _cost.add(fields["cost_usd"], role)


def event(name: str, **fields: object) -> None:
    """Log one event, count it, and put its fields on the open span."""
    record = {
        "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "event": name,
        "trace_id": TRACE.get(),
    }
    log.info(json.dumps(record | fields, default=str))
    _measure(name, fields)
    current = trace.get_current_span()
    if current.is_recording():
        current.set_attributes(
            {f"tic.{k}": v for k, v in fields.items() if isinstance(v, str | bool | int | float)}
        )
        if fields.get("status") == "error":
            current.set_status(trace.StatusCode.ERROR)


def error_fields(exc: BaseException) -> dict:
    """What can be kept about a failure. The message may hold request details, so it is not."""
    fields: dict = {"error": type(exc).__name__}
    for name in ("code", "finish_reason", "output_tokens"):
        value = getattr(exc, name, None)
        if isinstance(value, int) or (name == "finish_reason" and isinstance(value, str)):
            fields[name] = value
    return fields


def configure(path: Path | None = None, *, service: str = "turbine-copilot") -> None:
    """Send events to a file or stderr, and telemetry to a collector if one is set.

    Call once, from a script.
    """
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.FileHandler(path, encoding="utf-8")
    else:
        handler = logging.StreamHandler(sys.stderr)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        _export(service)


def _export(service: str) -> None:
    """OTLP over HTTP. Both providers flush when the process exits."""
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create({"service.name": service, "service.instance.id": str(uuid.uuid4())})
    spans = TracerProvider(resource=resource)
    spans.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(spans)
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=5000)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))
