"""One trace ID per request and one JSON line per event.

Callers pass metadata only: never questions, evidence, names or tokens.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger("turbine_integrity_copilot.events")
TRACE: ContextVar[str | None] = ContextVar("trace_id", default=None)


def valid_trace_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def use_trace_id(value: object = None) -> str:
    """Adopt a well-formed ID, or make one. Anything else from a caller is ignored."""
    trace_id = value if valid_trace_id(value) else uuid.uuid4().hex
    TRACE.set(trace_id)
    return trace_id


def event(name: str, **fields: object) -> None:
    record = {
        "at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "event": name,
        "trace_id": TRACE.get(),
    }
    log.info(json.dumps(record | fields, default=str))


def error_fields(exc: BaseException) -> dict:
    """What can be kept about a failure. The message may hold request details, so it is not."""
    fields: dict = {"error": type(exc).__name__}
    for name in ("code", "finish_reason", "output_tokens"):
        value = getattr(exc, name, None)
        if isinstance(value, int) or (name == "finish_reason" and isinstance(value, str)):
            fields[name] = value
    return fields


def configure(path: Path | None = None) -> None:
    """Send events to a file, or to stderr. Call once, from a script."""
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.FileHandler(path, encoding="utf-8")
    else:
        handler = logging.StreamHandler(sys.stderr)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
