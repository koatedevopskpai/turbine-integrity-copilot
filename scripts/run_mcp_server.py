"""Serve the read-only tools over MCP.

stdio (default) is for a local client that starts this process. http needs AUTH_ISSUER and
AUTH_JWKS, and callers need a token for the audience turbine-mcp (see scripts/dev_token.py).
The audit log goes to stderr, and to MCP_AUDIT_LOG if set.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import uvicorn  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from turbine_integrity_copilot import auth, observability  # noqa: E402
from turbine_integrity_copilot.mcp_tools.server import (  # noqa: E402
    SignedTokens,
    audit,
    build_server,
    http_app,
)


def main() -> None:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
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
    verifier = auth.from_env(auth.MCP_AUDIENCE)
    if not verifier:
        raise SystemExit("AUTH_ISSUER and AUTH_JWKS are required for http")
    public_url = os.environ.get("MCP_PUBLIC_URL", "").rstrip("/") or None
    if args.host != "127.0.0.1" and not public_url:
        raise SystemExit("MCP_PUBLIC_URL is required to listen beyond this machine")
    server = build_server(
        verifier=SignedTokens(verifier),
        url=public_url or f"http://127.0.0.1:{args.port}",
        retriever=args.retriever,
    )
    uvicorn.run(http_app(server, public_url), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
