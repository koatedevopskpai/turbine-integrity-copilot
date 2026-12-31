"""Serve the workflow over HTTP, keeping its state in Postgres.

Needs AUTH_ISSUER, AUTH_JWKS and DATABASE_URL, and Vertex access. Callers need a token for
the audience turbine-workflow (see scripts/dev_token.py). VISION_AGENT_URL and
VISION_AGENT_TOKEN add image inspection; MCP_URL and MCP_TOKEN run the searches over MCP.
"""

from __future__ import annotations

import argparse
import os
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from langgraph.checkpoint.postgres import PostgresSaver  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
from psycopg_pool import ConnectionPool  # noqa: E402

from turbine_integrity_copilot import auth, observability  # noqa: E402
from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.api.app import build_app  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM  # noqa: E402
from turbine_integrity_copilot.mcp_tools.client import MCPSearch, http_transport  # noqa: E402
from turbine_integrity_copilot.vision.client import A2AInspector  # noqa: E402


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8800")))
    args = parser.parse_args()
    observability.configure(service="turbine-api")

    verifier = auth.from_env(auth.WORKFLOW_AUDIENCE)
    database = os.environ.get("DATABASE_URL")
    if not verifier or not database:
        raise SystemExit("AUTH_ISSUER, AUTH_JWKS and DATABASE_URL are required")

    with ExitStack() as connections:
        pool = connections.enter_context(
            ConnectionPool(
                database,
                max_size=4,
                kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
                open=True,
            )
        )
        saver = PostgresSaver(pool)
        saver.setup()
        url, token = os.environ.get("VISION_AGENT_URL"), os.environ.get("VISION_AGENT_TOKEN")
        searches: dict = {}
        if os.environ.get("MCP_URL"):
            target = http_transport(os.environ["MCP_URL"], os.environ["MCP_TOKEN"])
            mcp = connections.enter_context(MCPSearch(target))
            searches = {
                "search_documents": mcp.search_documents,
                "search_work_orders": mcp.search_work_orders,
            }
        graph = build_graph(
            GeminiLLM(),
            checkpointer=saver,
            inspector=A2AInspector(url, token) if url and token else None,
            authorise=auth.authoriser(verifier),
            separate_duties=True,
            **searches,
        )
        uvicorn.run(build_app(graph=graph, verifier=verifier), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
