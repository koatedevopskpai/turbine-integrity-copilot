"""MCP server: five read-only tools. There is no draft, submit or write tool."""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

from turbine_integrity_copilot import auth, limits, observability, procedures, redaction, telemetry
from turbine_integrity_copilot.agents import safety
from turbine_integrity_copilot.retrieval import tools
from turbine_integrity_copilot.retrieval.bm25 import Hit

from .schemas import (
    ApprovedProcedure,
    FoundPassage,
    Passages,
    ProcedureStep,
    SafetyPolicy,
    SafetyRule,
)

audit = logging.getLogger("turbine_integrity_copilot.audit")

SCOPES = (
    "documents:read",
    "records:read",
    "safety:read",
    "procedures:read",
    "telemetry:read",
)
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)

Query = Annotated[str, Field(min_length=1, max_length=500)]
TopK = Annotated[int, Field(ge=1, le=10)]
AssetId = Annotated[str, Field(pattern=r"^WT-\d{2}$")]
IsoDate = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class SignedTokens:
    """Accept only a valid token issued for this server; its scopes decide which tools run."""

    def __init__(self, verifier: auth.TokenVerifier) -> None:
        self._verifier = verifier

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            who = self._verifier.verify(token)
        except auth.AuthError:
            return None
        return AccessToken(
            token=token,
            client_id=who.subject,
            scopes=sorted(who.scopes),
            expires_at=who.expires_at,
        )


def _passages(hits: list[Hit]) -> Passages:
    return Passages(results=[FoundPassage(**asdict(h.passage), score=h.score) for h in hits])


async def adopt_trace_id(context, call_next):
    """Use the caller's trace ID if it is well formed, so both sides log the same one."""
    meta = context.meta or {}
    observability.use_trace_id(meta.get("trace_id"))
    return await call_next(context)


def build_server(
    *,
    verifier: SignedTokens | None = None,
    url: str = "http://127.0.0.1:8802",
    retriever: str = "hybrid",
    search_documents: Callable[..., list[Hit]] = tools.search_documents,
    search_work_orders: Callable[..., list[Hit]] = tools.search_work_orders,
    limiter: limits.RateLimiter | None = None,
) -> MCPServer:
    """With a verifier every call needs a scoped token; without one, serve stdio only."""
    limiter = limiter or limits.RateLimiter(limits.TOOL_CALLS_PER_MINUTE)
    auth = None
    if verifier:
        auth = AuthSettings(issuer_url=url, resource_server_url=f"{url}/mcp")
    server = MCPServer(
        "turbine-integrity-tools",
        token_verifier=verifier,
        auth=auth,
        middleware=[adopt_trace_id],
    )

    def tool(name: str, scope: str):
        """Register a read-only tool that checks its scope and writes one audit line."""

        def register(function):
            @functools.wraps(function)
            def call(*args, **kwargs):
                token = get_access_token()
                record = {
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "trace_id": observability.TRACE.get(),
                    "tool": name,
                    "client": token.client_id if token else "local",
                    # Queries can hold personal or site details, so only a fingerprint is kept.
                    "arguments": hashlib.sha256(
                        json.dumps(kwargs, sort_keys=True, default=str).encode()
                    ).hexdigest()[:16],
                }
                started = time.perf_counter()
                outcome = "error"
                try:
                    if verifier and (token is None or scope not in token.scopes):
                        outcome = "denied"
                        raise ToolError(f"the token lacks the scope {scope}")
                    # Local stdio has one client, the process that started it.
                    if verifier and not limiter.allow(token.client_id):
                        outcome = "limited"
                        raise ToolError("rate limit reached; try again in a minute")
                    result = function(*args, **kwargs)
                    outcome = "ok"
                    return result
                finally:
                    record["outcome"] = outcome
                    record["ms"] = round((time.perf_counter() - started) * 1000)
                    audit.info(json.dumps(record))

            return server.tool(name=name, annotations=READ_ONLY)(call)

        return register

    @tool("search_documents", "documents:read")
    def documents(query: Query, top_k: TopK = 5, topic: str | None = None) -> Passages:
        """Search safety guidance and research papers. Returns passages with their source."""
        query = redaction.redact(query)[0]  # it is sent to the embedding model
        return _passages(search_documents(query, topic=topic, top_k=top_k, retriever=retriever))

    @tool("search_work_orders", "records:read")
    def work_orders(
        query: Query,
        top_k: TopK = 5,
        asset_id: AssetId | None = None,
        date_from: IsoDate | None = None,
        date_to: IsoDate | None = None,
    ) -> Passages:
        """Search past work orders and incidents (synthetic), optionally for one asset."""
        query = redaction.redact(query)[0]
        return _passages(
            search_work_orders(
                query,
                asset_id=asset_id,
                date_from=date_from,
                date_to=date_to,
                top_k=top_k,
                retriever=retriever,
            )
        )

    @tool("check_safety_policy", "safety:read")
    def check_safety_policy(description: Query) -> SafetyPolicy:
        """Hazards named in a task description and the fixed rules for them. Not exhaustive."""
        hazards = safety.hazards_in(description)
        return SafetyPolicy(
            hazards=sorted(hazards),
            rules=[SafetyRule(**asdict(r)) for r in safety.rules_for(hazards)],
        )

    @tool("get_approved_procedure", "procedures:read")
    def get_approved_procedure(task_type: Query, asset_id: AssetId) -> ApprovedProcedure:
        """The one approved procedure in force, if any. The procedures are fictional mock data."""
        found = procedures.approved(task_type, asset_id)
        if found is None:
            return ApprovedProcedure(found=False)
        return ApprovedProcedure(
            found=True,
            procedure_id=found.id,
            version=found.version,
            mock=found.mock,
            steps=[ProcedureStep(**s.model_dump()) for s in found.required_steps],
        )

    @tool("get_sensor_window", "telemetry:read")
    def sensor_window(
        asset_id: AssetId,
        signals: list[str] | None = None,
        start: IsoDate | None = None,
        end: IsoDate | None = None,
    ) -> telemetry.SensorWindow:
        """Sensor readings and rule-based flags for one turbine; the last seven days by default.

        A flag is not a diagnosis and no flag does not mean healthy.
        """
        try:
            return telemetry.get_sensor_window(asset_id, signals, start, end)
        except ValueError as exc:  # names the signal or the period that has data
            raise ToolError(str(exc)) from None

    return server


def http_app(server: MCPServer, public_url: str | None = None, **options):
    """The HTTP app. Behind a public address, accept only that Host and Origin."""
    if public_url:
        options["transport_security"] = TransportSecuritySettings(
            allowed_hosts=[urlsplit(public_url).netloc], allowed_origins=[public_url]
        )
    return server.streamable_http_app(**options)
