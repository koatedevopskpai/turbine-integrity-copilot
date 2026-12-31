"""MCP contract, auth and audit tests, with BM25 so they need no cloud access."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

import httpx2
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client, StdioServerParameters

from turbine_integrity_copilot import auth
from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.agents.schemas import (
    Draft,
    Plan,
    Quote,
    SearchQueries,
    Verdicts,
)
from turbine_integrity_copilot.limits import RateLimiter
from turbine_integrity_copilot.llm.fake import ScriptedLLM
from turbine_integrity_copilot.mcp_tools.client import MCPSearch, ToolUnavailable
from turbine_integrity_copilot.mcp_tools.server import SignedTokens, build_server

ROOT = Path(__file__).resolve().parents[1]
ISSUER = auth.LocalIssuer()
TOKEN = ISSUER.token("planner", auth.MCP_AUDIENCE, ["documents:read"])
NAMES = {
    "search_documents",
    "search_work_orders",
    "check_safety_policy",
    "get_approved_procedure",
    "get_sensor_window",
}


def _run(server, name, arguments):
    async def call():
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(call())


def test_only_the_read_only_tools_are_listed():
    async def listing():
        async with Client(build_server(retriever="bm25")) as client:
            return (await client.list_tools()).tools

    found = asyncio.run(listing())
    assert {t.name for t in found} == NAMES
    assert all(t.annotations.read_only_hint and t.output_schema for t in found)


def test_search_returns_passages_with_their_source():
    result = _run(
        build_server(retriever="bm25"), "search_documents", {"query": "confined space", "top_k": 2}
    )
    passages = result.structured_content["results"]
    assert len(passages) == 2 and all(p["chunk_id"] and p["licence"] for p in passages)


def test_the_approved_procedure_is_returned_and_a_missing_one_is_not_invented():
    server = build_server(retriever="bm25")
    found = _run(
        server, "get_approved_procedure", {"task_type": "converter_isolation", "asset_id": "WT-01"}
    ).structured_content
    assert found["found"] and found["version"] == "2.0" and found["mock"]
    missing = _run(
        server, "get_approved_procedure", {"task_type": "pitch_bearing", "asset_id": "WT-01"}
    ).structured_content
    assert missing["found"] is False and missing["steps"] == []


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("search_documents", {"query": "x" * 501}),
        ("search_documents", {"query": "ladder", "top_k": 1000}),
        ("search_work_orders", {"query": "ladder", "asset_id": "WT-01; drop"}),
        ("draft_work_order", {}),
    ],
)
def test_bad_arguments_and_unknown_tools_are_refused(name, arguments):
    try:
        assert _run(build_server(retriever="bm25"), name, arguments).is_error
    except Exception as exc:  # noqa: BLE001 - the SDK may raise a protocol error instead
        assert "Error" in type(exc).__name__


def test_each_call_is_audited_without_the_query_text(caplog):
    with caplog.at_level(logging.INFO, logger="turbine_integrity_copilot.audit"):
        _run(build_server(retriever="bm25"), "search_documents", {"query": "J. Smith ladder"})
    record = json.loads(caplog.records[-1].getMessage())
    assert (record["tool"], record["outcome"], record["client"]) == (
        "search_documents",
        "ok",
        "local",
    )
    assert "Smith" not in caplog.text


def _http(calls, limiter=None):
    """Run coroutines against the HTTP app with its lifespan started."""
    server = build_server(
        verifier=SignedTokens(ISSUER.verifier(auth.MCP_AUDIENCE)),
        retriever="bm25",
        limiter=limiter,
    )
    app = server.streamable_http_app(json_response=True, stateless_http=True)

    async def main():
        async with app.router.lifespan_context(app):
            results = []
            for token, body in calls:
                headers = {"Accept": "application/json, text/event-stream"}
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                transport = httpx2.ASGITransport(app=app)
                async with httpx2.AsyncClient(
                    transport=transport, base_url="http://127.0.0.1:8802", headers=headers
                ) as http:
                    results.append(await http.post("/mcp", json=body))
            return results

    return asyncio.run(main())


def _call(name, arguments):
    params = {"name": name, "arguments": arguments}
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}


def test_http_refuses_missing_expired_and_misdirected_tokens():
    body = _call("search_documents", {"query": "ladder"})
    bad = [
        None,
        "not-a-token",
        ISSUER.token("planner", auth.MCP_AUDIENCE, ["documents:read"], ttl=-120),
        ISSUER.token("planner", auth.WORKFLOW_AUDIENCE, ["documents:read"]),
        auth.LocalIssuer().token("planner", auth.MCP_AUDIENCE, ["documents:read"]),
    ]
    assert [r.status_code for r in _http([(token, body) for token in bad])] == [401] * len(bad)


def test_http_tools_need_their_own_scope():
    allowed, denied = _http(
        [
            (TOKEN, _call("search_documents", {"query": "ladder"})),
            (TOKEN, _call("search_work_orders", {"query": "blade"})),
        ]
    )
    assert allowed.json()["result"]["isError"] is False
    assert denied.json()["result"]["isError"] is True
    assert "records:read" in denied.text


def test_a_client_over_its_limit_is_refused_and_others_are_not():
    body = _call("search_documents", {"query": "ladder"})
    other = ISSUER.token("another-client", auth.MCP_AUDIENCE, ["documents:read"])
    first, second, third = _http([(TOKEN, body), (TOKEN, body), (other, body)], RateLimiter(1))
    assert first.json()["result"]["isError"] is False
    assert second.json()["result"]["isError"] is True and "rate limit" in second.text
    assert third.json()["result"]["isError"] is False


def test_the_graph_runs_its_searches_over_mcp():
    query = "What should we consider before using a ladder?"
    with MCPSearch(build_server(retriever="bm25")) as mcp:
        hit = mcp.search_documents(query, top_k=1)[0]
        llm = ScriptedLLM(
            Plan(in_scope=True, needs_work_history=False, wants_work_order=False, hazards=[]),
            SearchQueries(queries=["ladder use"]),
            Draft(
                answerable=True,
                quotes=[Quote(source=hit.passage.chunk_id, text=hit.passage.text)],
            ),
            Verdicts(),
        )
        graph = build_graph(
            llm,
            checkpointer=InMemorySaver(),
            search_documents=mcp.search_documents,
            search_work_orders=mcp.search_work_orders,
        )
        config = {"configurable": {"thread_id": "mcp"}}
        result = graph.invoke({"question": query, "asset_id": None}, config)
    assert hit.passage.chunk_id in [e["id"] for e in result["evidence"]]


def test_a_broken_tool_fails_closed():
    def broken(*args, **kwargs):
        raise RuntimeError("secret detail")

    with MCPSearch(build_server(search_documents=broken)) as mcp:
        with pytest.raises(ToolUnavailable) as error:
            mcp.search_documents("ladder")
    assert "secret" not in str(error.value)


def test_the_server_works_over_stdio():
    script = str(ROOT / "scripts" / "run_mcp_server.py")
    params = StdioServerParameters(command=sys.executable, args=[script, "--retriever", "bm25"])
    with MCPSearch(params) as mcp:
        assert mcp.search_work_orders("yaw fault", asset_id="WT-01", top_k=1)


def test_the_sensor_window_is_served_and_bad_signals_are_explained():
    server = build_server(retriever="bm25")
    window = _run(server, "get_sensor_window", {"asset_id": "WT-01"}).structured_content
    assert window["asset_id"] == "WT-01" and window["features"] and window["notes"]
    bad = _run(server, "get_sensor_window", {"asset_id": "WT-01", "signals": ["vibration"]})
    assert bad.is_error and "unknown signals" in bad.content[0].text
