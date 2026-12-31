"""Vision Inspector: an A2A 1.0 server with one skill, inspect_image."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from pathlib import Path

from a2a.helpers import get_data_parts, new_data_part, new_task_from_user_message
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.context import ServerCallContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    HTTPAuthSecurityScheme,
    SecurityRequirement,
    SecurityScheme,
    StringList,
)
from starlette.applications import Starlette
from starlette.authentication import SimpleUser
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from turbine_integrity_copilot import auth, limits, observability

from .images import read_jpeg
from .model import VisionModel
from .schemas import InspectRequest, InspectResult, VisionOutput

CARD_PATH = "/.well-known/agent-card.json"
MAX_CACHED = 256
MAX_TASKS = 256


class RateLimited(Exception):
    pass


class BoundedTaskStore(InMemoryTaskStore):
    """Keeps the newest tasks only, so requests cannot grow memory without limit.

    Tasks are still held per user: each client sees its own.
    """

    def __init__(self, limit: int = MAX_TASKS) -> None:
        super().__init__()
        self._limit = limit
        self._order: OrderedDict[tuple[str, str], ServerCallContext] = OrderedDict()

    async def save(self, task, context: ServerCallContext) -> None:
        await super().save(task, context)
        self._order.setdefault((context.user.user_name, task.id), context)
        while len(self._order) > self._limit:
            (_, oldest), owner_context = self._order.popitem(last=False)
            await super().delete(oldest, owner_context)


def agent_card(url: str) -> AgentCard:
    return AgentCard(
        name="Vision Inspector",
        description="Finds visible defects in a wind turbine blade photograph.",
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(url=url, protocol_binding="JSONRPC", protocol_version="1.0")
        ],
        capabilities=AgentCapabilities(streaming=False),
        security_schemes={
            "bearer": SecurityScheme(
                http_auth_security_scheme=HTTPAuthSecurityScheme(scheme="Bearer")
            )
        },
        security_requirements=[SecurityRequirement(schemes={"bearer": StringList()})],
        default_input_modes=["application/json"],
        default_output_modes=["application/json"],
        skills=[
            AgentSkill(
                id="inspect_image",
                name="Inspect blade image",
                description="Takes an image ID and checklist; returns defects with confidence.",
                tags=["wind", "blade", "vision"],
            )
        ],
    )


class InspectExecutor(AgentExecutor):
    def __init__(self, model: VisionModel, image_dir: Path, limiter: limits.RateLimiter) -> None:
        self._model = model
        self._limiter = limiter
        self._images = image_dir
        # One model call per message ID, so a client retry never pays or answers twice.
        self._calls: dict[str, asyncio.Task[VisionOutput]] = {}

    def _call(
        self, client: str, key: str, image: bytes, checklist: list[str]
    ) -> asyncio.Task[VisionOutput]:
        task = self._calls.get(key)
        if task is None or (task.done() and task.exception() is not None):
            # Only a new model call counts, so a retry of a running or finished one is free.
            if not self._limiter.allow(client):
                raise RateLimited
            if len(self._calls) >= MAX_CACHED:
                self._calls.pop(next(iter(self._calls)))
            task = asyncio.create_task(asyncio.to_thread(self._model.inspect, image, checklist))
            self._calls[key] = task
        return task

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        if context.current_task is None:
            await event_queue.enqueue_event(new_task_from_user_message(context.message))
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)
        try:
            data = get_data_parts(context.message.parts)
            request = InspectRequest.model_validate(data[0] if len(data) == 1 else None)
            image = await asyncio.to_thread(read_jpeg, self._images / f"{request.image_id}.jpg")
        except ValueError:
            await updater.reject()
            return
        await updater.start_work()
        with observability.span("vision inspect", carrier=request.traceparent):
            await self._inspect(context, updater, request, image)

    async def _inspect(
        self,
        context: RequestContext,
        updater: TaskUpdater,
        request: InspectRequest,
        image: bytes,
    ) -> None:
        # Set before the model task starts, which copies the context.
        observability.use_trace_id(request.trace_id)
        try:
            client = context.call_context.user.user_name
            # Per client, so one client's message ID never returns another's result.
            key = f"{client}:{context.message.message_id}:{request.image_id}"
            call = self._call(client, key, image, list(request.checklist))
            output = await asyncio.shield(call)
        except RateLimited:
            observability.event("inspection", status="rate_limited")
            await updater.reject()
            return
        except Exception as exc:  # noqa: BLE001 - details stay in the server log
            observability.event("inspection", status="error", **observability.error_fields(exc))
            await updater.failed()
            return
        observability.event(
            "inspection",
            status="ok" if output.image_usable else "unusable",
            findings=len(output.findings),
        )
        if not output.image_usable:
            await updater.requires_input()
            return
        result = InspectResult(
            image_id=request.image_id,
            findings=output.findings,
            model=self._model.name,
            trace_id=request.trace_id,
        )
        await updater.add_artifact([new_data_part(result.model_dump())], name="inspection")
        await updater.complete()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()


class BearerAuth:
    """Everything except the public Agent Card needs a signed token with the inspection scope."""

    def __init__(self, app, verifier: auth.TokenVerifier) -> None:
        self.app, self.verifier = app, verifier

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http" and scope["path"] != CARD_PATH:
            given = Request(scope).headers.get("authorization", "")
            kind, _, token = given.partition(" ")
            try:
                who = self.verifier.verify(token if kind == "Bearer" else None)
            except auth.AuthError:
                await JSONResponse({"error": "unauthorised"}, 401)(scope, receive, send)
                return
            if auth.VISION_SCOPE not in who.scopes:
                await JSONResponse({"error": "forbidden"}, 403)(scope, receive, send)
                return
            # The A2A library separates tasks by this user; without it all clients share them.
            scope["user"] = SimpleUser(who.subject)
        await self.app(scope, receive, send)


def build_app(
    *,
    model: VisionModel,
    image_dir: Path,
    verifier: auth.TokenVerifier,
    url: str,
    limiter: limits.RateLimiter | None = None,
    max_tasks: int = MAX_TASKS,
) -> Starlette:
    card = agent_card(url)
    executor = InspectExecutor(model, image_dir, limiter or limits.inspection_limiter())
    handler = DefaultRequestHandler(executor, BoundedTaskStore(max_tasks), card)
    routes = create_agent_card_routes(card) + create_jsonrpc_routes(handler, "/")
    return Starlette(routes=routes, middleware=[Middleware(BearerAuth, verifier=verifier)])
