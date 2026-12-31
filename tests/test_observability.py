"""One trace ID across the workflow, A2A and MCP; events carry metadata only."""

from __future__ import annotations

import json
import logging

import pytest
from google.genai import types
from langgraph.checkpoint.memory import InMemorySaver
from test_graph import _search

from turbine_integrity_copilot import observability
from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.agents.schemas import Draft, Plan, Quote, SearchQueries, Verdicts
from turbine_integrity_copilot.config import load_model_config
from turbine_integrity_copilot.llm.base import OutputTruncated
from turbine_integrity_copilot.llm.fake import ScriptedLLM
from turbine_integrity_copilot.llm.gemini import MAX_OUTPUT_TOKENS, GeminiLLM
from turbine_integrity_copilot.mcp_tools.client import MCPSearch
from turbine_integrity_copilot.mcp_tools.server import build_server
from turbine_integrity_copilot.vision.schemas import InspectResult

EVENTS = "turbine_integrity_copilot.events"
AUDIT = "turbine_integrity_copilot.audit"
QUESTION = "What should J. Smith consider before using a ladder?"
PLAN = Plan(in_scope=True, needs_work_history=False, wants_work_order=False, hazards=[])


class _Inspector:
    seen = None

    def inspect(self, image_id, asset_id, trace_id):
        self.seen = trace_id
        return InspectResult(image_id=image_id, findings=[], model="m", trace_id=trace_id)


def _records(caplog, name):
    return [json.loads(r.getMessage()) for r in caplog.records if r.name == name]


def test_one_trace_id_covers_the_graph_the_inspector_and_mcp(caplog):
    inspector = _Inspector()
    with caplog.at_level(logging.INFO), MCPSearch(build_server(retriever="bm25")) as mcp:
        hit = mcp.search_documents("ladder", top_k=1)[0]
        caplog.clear()
        llm = ScriptedLLM(
            PLAN,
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
            inspector=inspector,
        )
        result = graph.invoke(
            {"question": QUESTION, "asset_id": None, "image_id": "7"},
            {"configurable": {"thread_id": "t"}},
        )
    trace_id = result["trace_id"]
    events, audits = _records(caplog, EVENTS), _records(caplog, AUDIT)
    assert observability.valid_trace_id(trace_id) and inspector.seen == trace_id
    assert events and {e["trace_id"] for e in events} == {trace_id}
    assert audits and {a["trace_id"] for a in audits} == {trace_id}
    assert {"node", "llm_call"} <= {e["event"] for e in events}
    assert "Smith" not in caplog.text and "ladder use" not in caplog.text


def test_a_caller_cannot_inject_text_as_a_trace_id():
    used = observability.use_trace_id('x","approved":true')
    assert observability.valid_trace_id(used)


class _Truncated:
    """A reply cut off at the output limit."""

    text = '{"answerable": tr'
    model_version = "fake"
    usage_metadata = types.GenerateContentResponseUsageMetadata(
        candidates_token_count=315, thoughts_token_count=7863
    )
    candidates = [types.Candidate(finish_reason=types.FinishReason.MAX_TOKENS)]


def test_a_truncated_reply_is_named_as_such():
    llm = GeminiLLM.__new__(GeminiLLM)
    llm._types = types
    llm._config = load_model_config(load_env=False)
    llm._client = type("C", (), {})()
    seen = {}

    def generate_content(**kwargs):
        seen.update(limit=kwargs["config"].max_output_tokens)
        return _Truncated()

    llm._client.models = type("M", (), {"generate_content": staticmethod(generate_content)})()
    with pytest.raises(OutputTruncated) as error:
        llm.generate("drafter", "system", "prompt", Draft)
    assert (error.value.finish_reason, error.value.output_tokens) == ("MAX_TOKENS", 8178)
    assert seen["limit"] == MAX_OUTPUT_TOKENS >= 32_000


def test_a_failed_model_call_logs_why_and_fails_closed(caplog):
    llm = ScriptedLLM(OutputTruncated("MAX_TOKENS", 8178))
    graph = build_graph(
        llm, checkpointer=InMemorySaver(), search_documents=_search, search_work_orders=_search
    )
    with caplog.at_level(logging.INFO):
        result = graph.invoke(
            {"question": QUESTION, "asset_id": None}, {"configurable": {"thread_id": "f"}}
        )
    assert result["limited"] == "supervisor: OutputTruncated"
    failed = [e for e in _records(caplog, EVENTS) if e.get("status") == "error"]
    assert failed and failed[0]["finish_reason"] == "MAX_TOKENS"
    assert failed[0]["output_tokens"] == 8178
