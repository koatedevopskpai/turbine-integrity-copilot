"""Ask, read, confirm and approve over HTTP.

Every call but /health needs a signed token for the workflow. The names recorded come from
the token. Each request has an owner; others get "not found" unless they may decide it.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from typing import Any

from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from turbine_integrity_copilot import auth, limits, observability, redaction

MAX_BODY_BYTES = 8192
REQUEST_ID = re.compile(r"[0-9a-f]{32}")
DECIDERS = {auth.CONFIRM_SCOPE, auth.APPROVE_SCOPE}
VISIBLE = (
    "status",
    "redactions",
    "limited",
    "reason",
    "notice",
    "inspection",
    "answer",
    "safety",
    "task_confirmation",
    "approval",
    "trace_id",
    "llm_calls",
    "cost_usd",
)
WAITING = {"confirm_task": ("confirm", "awaiting_confirmation"), "approval": ("approve", None)}


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    question: str = Field(min_length=1, max_length=1000)
    asset_id: str | None = Field(default=None, max_length=16)
    is_job: bool = False  # say so, and the job still reaches confirmation if planning fails
    image_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")


class Confirm(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task_type: str | None = Field(max_length=64)


class Approve(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    approved: bool


class Refused(Exception):
    def __init__(self, status: int, error: str) -> None:
        self.status, self.error = status, error


def _config(request_id: str) -> dict:
    return {"configurable": {"thread_id": request_id}}


def build_app(
    *,
    graph: Any,
    verifier: auth.TokenVerifier,
    ask_limiter: limits.RateLimiter | None = None,
    call_limiter: limits.RateLimiter | None = None,
) -> Starlette:
    """The graph must have been compiled with a checkpointer and the same verifier."""
    ask_limiter = ask_limiter or limits.api_ask_limiter()
    call_limiter = call_limiter or limits.RateLimiter(limits.API_CALLS_PER_MINUTE)
    busy: set[str] = set()
    busy_lock = threading.Lock()

    def authenticate(request: Request, limiter: limits.RateLimiter) -> tuple[auth.Principal, str]:
        token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        try:
            who = verifier.verify(token)
        except auth.AuthError as exc:
            raise Refused(401, str(exc)) from None
        if not limiter.allow(who.subject):
            raise Refused(429, "rate limit reached")
        return who, token

    def require(who: auth.Principal, scope: str) -> None:
        if scope not in who.scopes:
            raise Refused(403, f"the token lacks the scope {scope}")

    async def body(request: Request, model: type[BaseModel]) -> BaseModel:
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_BODY_BYTES:
                raise Refused(413, "the request is too large")
        try:
            return model.model_validate(json.loads(bytes(data)))
        except (ValueError, ValidationError):
            # The reason is not echoed: it would repeat what was sent.
            raise Refused(422, "the request body is not valid") from None

    def view(request_id: str, snapshot: Any) -> dict:
        values = snapshot.values
        shown = {"request_id": request_id}
        shown |= {k: values[k] for k in VISIBLE if values.get(k) is not None}
        pending = [i for task in snapshot.tasks for i in task.interrupts]
        if pending and snapshot.next:
            action, status = WAITING[snapshot.next[0]]
            shown["waiting_for"] = {"action": action} | pending[0].value
            shown["status"] = status or values.get("status")
        elif snapshot.next:
            shown["status"] = "incomplete"  # it stopped part way, for example on a restart
        return shown

    def owned(request: Request) -> tuple[str, Any]:
        request_id = request.path_params["request_id"]
        if not REQUEST_ID.fullmatch(request_id):
            raise Refused(404, "not found")
        snapshot = graph.get_state(_config(request_id))
        if not snapshot.values:
            raise Refused(404, "not found")
        return request_id, snapshot

    def start(who: auth.Principal, asked: Ask) -> dict:
        request_id = uuid.uuid4().hex
        with observability.span("request", root=True):
            request = redaction.prepare(asked.model_dump() | {"owner": who.subject})
            graph.invoke(request, _config(request_id))
        return view(request_id, graph.get_state(_config(request_id)))

    def read(request: Request, who: auth.Principal) -> dict:
        request_id, snapshot = owned(request)
        if snapshot.values.get("owner") != who.subject and not DECIDERS & who.scopes:
            raise Refused(404, "not found")
        return view(request_id, snapshot)

    def resume(request: Request, node: str, decision: dict, token: str) -> dict:
        request_id, _ = owned(request)
        with busy_lock:
            if request_id in busy:
                raise Refused(409, "this request is being decided")
            busy.add(request_id)
        try:
            # Read again now that no one else in this process can change it.
            if graph.get_state(_config(request_id)).next != (node,):
                raise Refused(409, "this request is not waiting for that")
            with observability.span("decision", root=True), auth.credential(token):
                graph.invoke(Command(resume=decision), _config(request_id))
            shown = view(request_id, graph.get_state(_config(request_id)))
        finally:
            with busy_lock:
                busy.discard(request_id)
        refused = shown.get("waiting_for", {}).get("error")
        if refused and shown["waiting_for"]["action"] == WAITING[node][0]:
            raise Refused(403, refused)
        return shown

    def endpoint(handle):
        async def respond(request: Request) -> JSONResponse:
            headers = {"Cache-Control": "no-store"}
            try:
                status, content = await handle(request)
            except Refused as exc:
                status, content = exc.status, {"error": exc.error}
            except Exception as exc:  # noqa: BLE001 - no detail may reach the caller
                observability.event("api_error", **observability.error_fields(exc))
                status, content = 503, {"error": "the service could not complete the request"}
            return JSONResponse(content, status, headers=headers)

        return respond

    async def ask(request: Request):
        who, _ = authenticate(request, ask_limiter)
        require(who, auth.ASK_SCOPE)
        asked = await body(request, Ask)
        return 201, await run_in_threadpool(start, who, asked)

    async def get(request: Request):
        who, _ = authenticate(request, call_limiter)
        if not ({auth.READ_SCOPE} | DECIDERS) & who.scopes:
            raise Refused(403, f"the token lacks the scope {auth.READ_SCOPE}")
        return 200, await run_in_threadpool(read, request, who)

    async def confirm(request: Request):
        who, token = authenticate(request, call_limiter)
        require(who, auth.CONFIRM_SCOPE)
        decision = (await body(request, Confirm)).model_dump()
        return 200, await run_in_threadpool(resume, request, "confirm_task", decision, token)

    async def approve(request: Request):
        who, token = authenticate(request, call_limiter)
        require(who, auth.APPROVE_SCOPE)
        decision = (await body(request, Approve)).model_dump()
        return 200, await run_in_threadpool(resume, request, "approval", decision, token)

    async def health(request: Request):
        return 200, {"status": "ok"}

    return Starlette(
        routes=[
            Route("/health", endpoint(health), methods=["GET"]),
            Route("/requests", endpoint(ask), methods=["POST"]),
            Route("/requests/{request_id}", endpoint(get), methods=["GET"]),
            Route("/requests/{request_id}/confirm", endpoint(confirm), methods=["POST"]),
            Route("/requests/{request_id}/approve", endpoint(approve), methods=["POST"]),
        ]
    )
