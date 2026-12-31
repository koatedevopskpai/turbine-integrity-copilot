"""A workflow API with a scripted model, shared by the API tests."""

from __future__ import annotations

import asyncio

import httpx
from test_graph import ANSWER, ISSUER, QUERIES, TASK, ScriptedLLM, _plan, _search

from turbine_integrity_copilot import auth
from turbine_integrity_copilot.agents.graph import build_graph
from turbine_integrity_copilot.agents.schemas import Verdicts
from turbine_integrity_copilot.api.app import build_app

VERIFIER = ISSUER.verifier(auth.WORKFLOW_AUDIENCE)
JOB = {"question": "Investigate the yaw fault", "asset_id": "WT-01"}
QUESTION = {"question": "Check the converter cabinet", "asset_id": "WT-01"}


def token(subject, *scopes, **claims):
    audience = claims.pop("audience", auth.WORKFLOW_AUDIENCE)
    return ISSUER.token(subject, audience, list(scopes), **claims)


ASKER = token("asker", auth.ASK_SCOPE, auth.READ_SCOPE)
OTHER = token("other", auth.ASK_SCOPE, auth.READ_SCOPE)
PLANNER = token("planner", auth.CONFIRM_SCOPE)
APPROVER = token("approver", auth.APPROVE_SCOPE)


def script(job: bool) -> ScriptedLLM:
    plan = _plan(wants_work_order=True, task_type=TASK) if job else _plan()
    return ScriptedLLM(plan, QUERIES, ANSWER, Verdicts())


def app_for(llm, checkpointer, inspector=None, budgets=None, **options):
    graph = build_graph(
        llm,
        checkpointer=checkpointer,
        inspector=inspector,
        authorise=auth.authoriser(VERIFIER),
        separate_duties=True,
        search_documents=_search,
        search_work_orders=_search,
        **({"budgets": budgets} if budgets else {}),
    )
    return build_app(graph=graph, verifier=VERIFIER, **options)


def call(app, method, path, bearer=None, **kwargs):
    async def send():
        transport = httpx.ASGITransport(app=app)
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as http:
            return await http.request(method, path, headers=headers, **kwargs)

    reply = asyncio.run(send())
    return reply.status_code, reply.json()
