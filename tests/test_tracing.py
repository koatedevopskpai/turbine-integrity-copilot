"""OpenTelemetry spans: one trace across the workflow, A2A and MCP, with no content in them."""

from __future__ import annotations

import logging

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from PIL import Image
from test_graph import _search

from turbine_integrity_copilot import auth, observability
from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.agents.schemas import Draft, Plan, Quote, SearchQueries, Verdicts
from turbine_integrity_copilot.llm.fake import ScriptedLLM
from turbine_integrity_copilot.mcp_tools.client import MCPSearch, ToolUnavailable
from turbine_integrity_copilot.mcp_tools.server import build_server
from turbine_integrity_copilot.vision.client import A2AInspector
from turbine_integrity_copilot.vision.schemas import Finding, VisionOutput
from turbine_integrity_copilot.vision.service import build_app

URL = "http://vision.test"
ISSUER = auth.LocalIssuer()
VERIFIER = ISSUER.verifier(auth.VISION_AUDIENCE)
TOKEN = ISSUER.token("supervisor", auth.VISION_AUDIENCE, [auth.VISION_SCOPE])
PLAN = Plan(in_scope=True, needs_work_history=False, wants_work_order=False, hazards=[])


@pytest.fixture(scope="module")
def exporter():
    # The global provider can be set only once in a process.
    provider = TracerProvider()
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    trace.set_tracer_provider(provider)
    return memory


class _Vision:
    name = "scripted-vision"

    def inspect(self, image, checklist):
        observability.event("llm_call", role="vision-inspector", input_tokens=5, output_tokens=2)
        return VisionOutput(image_usable=True, findings=[Finding(defect="crack", confidence=0.9)])


def test_one_trace_covers_the_graph_the_vision_service_and_mcp(exporter, tmp_path, caplog):
    Image.new("RGB", (32, 32), "white").save(tmp_path / "7.jpg")
    app = build_app(model=_Vision(), image_dir=tmp_path, verifier=VERIFIER, url=URL)
    inspector = A2AInspector(URL, TOKEN, transport=httpx.ASGITransport(app=app))
    with caplog.at_level(logging.INFO), MCPSearch(build_server(retriever="bm25")) as mcp:
        hit = mcp.search_documents("ladder", top_k=1)[0]
        exporter.clear()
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
        with observability.span("request", root=True):
            result = graph.invoke(
                {"question": "What should J. Smith check?", "asset_id": None, "image_id": "7"},
                {"configurable": {"thread_id": "t"}},
            )
    spans = exporter.get_finished_spans()
    by_id = {s.context.span_id: s for s in spans}
    named = {s.name: s for s in spans}
    assert result["inspection"]["status"] == "completed"
    assert {f"{s.context.trace_id:032x}" for s in spans} == {result["trace_id"]}
    assert named["request"].parent is None
    assert by_id[named["vision inspect"].parent.span_id].name == "node inspect_image"
    assert named["llm supervisor"].attributes["tic.role"] == "supervisor"
    assert any("search_documents" in s.name for s in spans)
    said = " ".join(f"{s.name} {dict(s.attributes or {})} {s.events}" for s in spans)
    assert "Smith" not in said and "ladder" not in said and hit.passage.text[:40] not in said


def test_a_failure_marks_the_span_without_its_message(exporter):
    exporter.clear()
    graph = build_graph(
        ScriptedLLM(RuntimeError("secret detail")),
        checkpointer=InMemorySaver(),
        search_documents=_search,
        search_work_orders=_search,
    )
    graph.invoke({"question": "Ladder?", "asset_id": None}, {"configurable": {"thread_id": "e"}})
    spans = exporter.get_finished_spans()
    failed = [s for s in spans if s.status.status_code is trace.StatusCode.ERROR]
    # The node falls back to a limited result, so only the model call is marked.
    assert {s.name for s in failed} == {"llm supervisor"}
    assert "secret" not in " ".join(f"{dict(s.attributes)} {s.events} {s.status}" for s in spans)


def test_a_failing_tool_leaves_no_detail_in_spans(exporter):
    def broken(*args, **kwargs):
        raise RuntimeError("secret detail")

    exporter.clear()
    with MCPSearch(build_server(search_documents=broken)) as mcp:
        with pytest.raises(ToolUnavailable):
            mcp.search_documents("ladder")
    spans = exporter.get_finished_spans()
    assert "secret" not in " ".join(f"{dict(s.attributes)} {s.events} {s.status}" for s in spans)


def test_only_results_are_counted_as_outcomes(monkeypatch):
    counted = []
    monkeypatch.setattr(observability._outcomes, "add", lambda n, attrs: counted.append(attrs))
    for outcome in ("running", "answered", None):
        observability.event("node", node="x", status="ok", ms=1, outcome=outcome)
    observability.event("node", node="x", status="error", ms=1)
    assert [a["outcome"] for a in counted] == ["answered", "failed"]
