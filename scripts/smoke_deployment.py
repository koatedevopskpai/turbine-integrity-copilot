"""Check running services: bad tokens are refused and a good one gets an answer.

    uv run python scripts/smoke_deployment.py --vision-url https://... --mcp-url https://...

Signs with the development key in .auth/ (scripts/dev_token.py creates it). Calls Vertex twice.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import httpx  # noqa: E402

from turbine_integrity_copilot import auth, observability  # noqa: E402
from turbine_integrity_copilot.mcp_tools.client import (  # noqa: E402
    MCPSearch,
    ToolUnavailable,
    http_transport,
)
from turbine_integrity_copilot.vision.client import A2AInspector, ImageUnusable  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vision-url", required=True)
    parser.add_argument("--mcp-url", required=True)
    parser.add_argument("--image", default="1")
    args = parser.parse_args()
    vision, mcp = args.vision_url.rstrip("/"), args.mcp_url.rstrip("/")
    issuer = auth.LocalIssuer((ROOT / ".auth" / "dev_key.pem").read_bytes())
    trace_id = uuid.uuid4().hex
    observability.use_trace_id(trace_id)
    failed = 0

    def report(name: str, ok: bool, detail: object) -> None:
        nonlocal failed
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    def token(audience: str, scopes: list[str], **options) -> str:
        return issuer.token("smoke-test", audience, scopes, **options)

    services = (
        ("vision", f"{vision}/", auth.VISION_AUDIENCE, auth.MCP_AUDIENCE, [auth.VISION_SCOPE]),
        ("mcp", f"{mcp}/mcp", auth.MCP_AUDIENCE, auth.VISION_AUDIENCE, ["documents:read"]),
    )
    with httpx.Client(timeout=120) as http:
        for name, url, audience, other, scopes in services:
            refused = {
                "no token": (None, 401),
                "expired token": (token(audience, scopes, ttl=-600), 401),
                "token for another service": (token(other, scopes), 401),
            }
            if name == "vision":
                refused["token without the scope"] = (token(audience, []), 403)
            for case, (value, expected) in refused.items():
                headers = {"Authorization": f"Bearer {value}"} if value else {}
                status = http.post(url, headers=headers, json={}).status_code
                report(f"{name}, {case}", status == expected, f"HTTP {status}")

    good = token(auth.VISION_AUDIENCE, [auth.VISION_SCOPE])
    try:
        result = A2AInspector(vision, good).inspect(args.image, None, trace_id)
        found = [f.defect for f in result.findings]
        report("vision, valid token", True, f"image {args.image}: {found} from {result.model}")
    except ImageUnusable:
        report("vision, valid token", True, f"image {args.image}: judged unusable")
    except Exception as exc:  # noqa: BLE001 - reported, then the run fails
        report("vision, valid token", False, f"{type(exc).__name__}: {exc}")

    for case, scopes, allowed in (
        ("token without the scope", [], False),
        ("valid token", ["documents:read"], True),
    ):
        ok, detail = False, "no connection"
        try:
            with MCPSearch(http_transport(mcp, token(auth.MCP_AUDIENCE, scopes))) as search:
                try:
                    hits = search.search_documents("rescue plan for work at height", top_k=3)
                    ok, detail = allowed and bool(hits), f"{len(hits)} passages"
                except ToolUnavailable as exc:
                    ok, detail = not allowed, f"refused ({exc})"
        except Exception as exc:  # noqa: BLE001 - reported, then the run fails
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        report(f"mcp, {case}", ok, detail)

    print(f"trace_id {trace_id}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
