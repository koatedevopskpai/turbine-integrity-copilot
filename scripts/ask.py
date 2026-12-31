"""Run one request through the workflow with live Vertex models.

    uv run python scripts/ask.py "How should we make a converter cabinet safe?" --asset WT-02
    uv run python scripts/ask.py "Raise a work order for the blade erosion" --asset WT-01

A job request stops for you to confirm the task type, and a work order stops for approval.
Approval records a decision; nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402
from mcp import StdioServerParameters  # noqa: E402
from mcp.client.stdio import get_default_environment  # noqa: E402

from turbine_integrity_copilot import auth, observability, redaction  # noqa: E402
from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM  # noqa: E402
from turbine_integrity_copilot.mcp_tools.client import (  # noqa: E402
    MCPSearch,
    http_transport,
)
from turbine_integrity_copilot.vision.client import A2AInspector  # noqa: E402


def stdio_server() -> StdioServerParameters:
    """Start the tool server as a child process, passing only what Vertex needs."""
    names = (
        "GOOGLE_CLOUD_PROJECT",
        "GOOGLE_CLOUD_LOCATION",
        "GOOGLE_APPLICATION_CREDENTIALS",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
    )
    env = get_default_environment() | {n: os.environ[n] for n in names if os.environ.get(n)}
    return StdioServerParameters(
        command=sys.executable, args=[str(ROOT / "scripts" / "run_mcp_server.py")], env=env
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--asset", help="asset ID such as WT-01")
    parser.add_argument("--job", action="store_true", help="this is a request for a job")
    parser.add_argument("--image", help="blade image ID, inspected by the Vision Inspector")
    parser.add_argument(
        "--mcp", help="run the searches over MCP: 'stdio', or a server URL with MCP_TOKEN set"
    )
    args = parser.parse_args()
    log_file = os.environ.get("EVENT_LOG")
    observability.configure(Path(log_file) if log_file else ROOT / "logs" / "events.jsonl")
    with ExitStack() as connections:
        with observability.span("request", root=True):
            return ask(args, connections)


def ask(args: argparse.Namespace, connections: ExitStack) -> int:

    url, token = os.environ.get("VISION_AGENT_URL"), os.environ.get("VISION_AGENT_TOKEN")
    inspector = A2AInspector(url, token) if url and token else None
    searches: dict = {}
    if args.mcp:
        if args.mcp == "stdio":
            target = stdio_server()
        else:
            target = http_transport(args.mcp, os.environ["MCP_TOKEN"])
        # Closed when the request ends; its thread would otherwise keep the process alive.
        mcp = connections.enter_context(MCPSearch(target))
        searches = {
            "search_documents": mcp.search_documents,
            "search_work_orders": mcp.search_work_orders,
        }
    graph = build_graph(
        GeminiLLM(),
        checkpointer=InMemorySaver(),
        inspector=inspector,
        authorise=auth.authoriser(auth.from_env(auth.WORKFLOW_AUDIENCE)),
        **searches,
    )
    config = {"configurable": {"thread_id": "cli"}}
    request = redaction.prepare(
        {
            "question": args.question,
            "asset_id": args.asset,
            "image_id": args.image,
            "is_job": args.job,
        }
    )
    if request["redactions"]:
        print(f"Removed from the question before use: {request['redactions']}")
    result = graph.invoke(request, config)

    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        if payload.get("error"):
            print(f"Refused: {payload['error']}. Nothing was confirmed or approved.")
            return 1
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        if "options" in payload:
            task = input("Task type (from the options), or blank for none: ").strip()
            decision = {"task_type": task or None}
        else:
            decision = {"approved": input("Type yes to approve: ").strip().lower() == "yes"}
        # The token says who decided; it is never echoed or stored with the request.
        token = os.environ.get("WORKFLOW_TOKEN") or getpass.getpass(
            f"Token with the scope {payload['required_scope']}: "
        )
        with auth.credential(token.strip()):
            result = graph.invoke(Command(resume=decision), config)

    keys = (
        "trace_id",
        "status",
        "limited",
        "reason",
        "notice",
        "inspection",
        "answer",
        "safety",
        "approval",
        "llm_calls",
        "tokens",
        "cost_usd",
        "unpriced_calls",
        "trace",
    )
    print(json.dumps({k: result[k] for k in keys if k in result}, indent=2, ensure_ascii=False))
    return 0 if result.get("status") != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
