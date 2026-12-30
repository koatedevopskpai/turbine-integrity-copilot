"""Behind a public address the server answers to that host only."""

import asyncio

import httpx2

from turbine_integrity_copilot import auth
from turbine_integrity_copilot.mcp_tools.server import SignedTokens, build_server, http_app

URL = "https://tools.example.test"


def _status(host: str) -> int:
    issuer = auth.LocalIssuer()
    server = build_server(
        verifier=SignedTokens(issuer.verifier(auth.MCP_AUDIENCE)), url=URL, retriever="bm25"
    )
    app = http_app(server, URL, json_response=True, stateless_http=True)
    token = issuer.token("tester", auth.MCP_AUDIENCE, ["documents:read"])

    async def call() -> int:
        async with server.session_manager.run():
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(transport=transport, base_url=f"https://{host}") as http:
                response = await http.post(
                    "/mcp",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json, text/event-stream",
                    },
                    json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
                )
        return response.status_code

    return asyncio.run(call())


def test_the_public_host_is_accepted_and_another_is_refused():
    assert _status("tools.example.test") not in (401, 403, 421)
    assert _status("elsewhere.example.test") == 421
