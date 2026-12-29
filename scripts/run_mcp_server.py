"""Serve the read-only tools over MCP.

stdio (default) is for a local client that starts this process. http needs MCP_TOKENS, a JSON
object such as {"<16+ character token>": {"client_id": "planner", "scopes": ["documents:read"]}}.
The audit log goes to stderr, and to MCP_AUDIT_LOG if set.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from turbine_integrity_copilot import observability  # noqa: E402
from turbine_integrity_copilot.mcp_tools.server import (  # noqa: E402
    StaticTokens,
    audit,
    build_server,
)


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--port", type=int, default=8802)
    parser.add_argument("--retriever", choices=["bm25", "dense", "hybrid"], default="hybrid")
    args = parser.parse_args()
    observability.configure(service="turbine-mcp-tools")

    # stdout belongs to the protocol under stdio, so logs go to stderr.
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if os.environ.get("MCP_AUDIT_LOG"):
        handlers.append(logging.FileHandler(os.environ["MCP_AUDIT_LOG"], encoding="utf-8"))
    for handler in handlers:
        audit.addHandler(handler)
    audit.setLevel(logging.INFO)
    audit.propagate = False

    if args.transport == "stdio":
        build_server(retriever=args.retriever).run("stdio")
        return
    tokens = json.loads(os.environ.get("MCP_TOKENS") or "{}")
    if not tokens:
        raise SystemExit("MCP_TOKENS is required for http")
    server = build_server(
        verifier=StaticTokens(tokens),
        url=f"http://127.0.0.1:{args.port}",
        retriever=args.retriever,
    )
    uvicorn.run(server.streamable_http_app(), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
