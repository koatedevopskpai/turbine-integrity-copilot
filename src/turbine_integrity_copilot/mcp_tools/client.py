"""The graph's side: the two searches, called over MCP and validated on return."""

from __future__ import annotations

from contextlib import AbstractContextManager
from functools import partial

import httpx2
from anyio.from_thread import start_blocking_portal
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from turbine_integrity_copilot import observability
from turbine_integrity_copilot.retrieval.bm25 import Hit
from turbine_integrity_copilot.retrieval.store import Passage

from .schemas import FoundPassage, Passages


class ToolUnavailable(RuntimeError):
    """The tool could not be called or returned something unexpected."""


def http_transport(url: str, token: str):
    client = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60)
    return streamable_http_client(f"{url.rstrip('/')}/mcp", http_client=client)


def _hit(found: FoundPassage) -> Hit:
    return Hit(Passage(**found.model_dump(exclude={"score"})), found.score)


class MCPSearch(AbstractContextManager):
    """One connection kept open in a background thread, usable from the synchronous graph."""

    def __init__(self, target, *, timeout: float = 60.0) -> None:
        self._target, self._timeout = target, timeout

    def __enter__(self) -> MCPSearch:
        self._portal_manager = start_blocking_portal()
        self._portal = self._portal_manager.__enter__()
        client = Client(self._target, read_timeout_seconds=self._timeout)
        self._client_manager = self._portal.wrap_async_context_manager(client)
        try:
            self._client = self._client_manager.__enter__()
        except BaseException:
            self._portal_manager.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc) -> None:
        try:
            self._client_manager.__exit__(*exc)
        finally:
            self._portal_manager.__exit__(*exc)

    def _call(self, name: str, arguments: dict) -> list[Hit]:
        arguments = {k: v for k, v in arguments.items() if v is not None}
        # Read here: the connection's thread does not share this thread's context.
        trace_id = observability.TRACE.get()
        meta = {"trace_id": trace_id} if trace_id else None
        try:
            call = partial(self._client.call_tool, name, arguments, meta=meta)
            result = self._portal.call(call)
            if result.is_error:
                raise ToolUnavailable(f"{name} returned an error")
            found = Passages.model_validate(result.structured_content)
        except ToolUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - any failure must fail the run closed
            raise ToolUnavailable(f"{name}: {type(exc).__name__}") from None
        return [_hit(f) for f in found.results]

    def search_documents(self, query: str, *, topic: str | None = None, top_k: int = 5):
        arguments = {"query": query[:500], "top_k": top_k, "topic": topic}
        return self._call("search_documents", arguments)

    def search_work_orders(self, query: str, *, asset_id: str | None = None, top_k: int = 5):
        arguments = {"query": query[:500], "top_k": top_k, "asset_id": asset_id}
        return self._call("search_work_orders", arguments)
