"""The supervisor's side: call the Vision Inspector over A2A and trust nothing it returns."""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Protocol
from urllib.parse import urlsplit

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_message
from a2a.types import Role, SendMessageRequest, TaskState

from turbine_integrity_copilot import observability
from turbine_integrity_copilot.llm import retry

from .schemas import InspectRequest, InspectResult


class InspectionUnavailable(RuntimeError):
    """No usable result. The message is one of a fixed set of reasons."""


class ImageUnusable(RuntimeError):
    pass


class Inspector(Protocol):
    def inspect(self, image_id: str, asset_id: str | None, trace_id: str) -> InspectResult: ...


class A2AInspector:
    def __init__(
        self,
        url: str,
        token: str,
        *,
        timeout: float = 120.0,
        attempts: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url, self._token = url.rstrip("/"), token
        self._timeout, self._attempts, self._transport = timeout, attempts, transport

    def inspect(self, image_id: str, asset_id: str | None, trace_id: str) -> InspectResult:
        try:
            request = InspectRequest(
                image_id=image_id,
                asset_id=asset_id,
                trace_id=trace_id,
                traceparent=observability.traceparent(),
            )
        except ValueError:
            raise InspectionUnavailable("invalid request") from None
        return asyncio.run(self._retrying(request))

    async def _retrying(self, request: InspectRequest) -> InspectResult:
        # The same message ID on every attempt lets the server avoid a second model call.
        message_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{request.trace_id}:{request.image_id}"))
        reason = "unreachable"
        for attempt in range(1, self._attempts + 1):
            started = time.monotonic()
            try:
                return await asyncio.wait_for(self._once(request, message_id), self._timeout)
            except (TimeoutError, httpx.TimeoutException) as exc:
                reason, failure = "timed out", exc
            except httpx.TransportError as exc:
                reason, failure = "unreachable", exc
            observability.event(
                "model_attempt",
                role="vision-service",
                model=None,
                attempt=attempt,
                max_attempts=self._attempts,
                status=retry.status_of(failure),
                ms=round((time.monotonic() - started) * 1000),
                decision="retry" if attempt < self._attempts else "attempts_used",
            )
        raise InspectionUnavailable(reason)

    async def _once(self, request: InspectRequest, message_id: str) -> InspectResult:
        statuses: list[int] = []

        async def record(response: httpx.Response) -> None:
            statuses.append(response.status_code)

        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=self._timeout,
            transport=self._transport,
            event_hooks={"response": [record]},
        ) as http:
            try:
                card = await A2ACardResolver(http, self._url).get_agent_card()
                # The card must not send the token anywhere but the configured service.
                allowed = urlsplit(self._url)[:2]
                if any(urlsplit(i.url)[:2] != allowed for i in card.supported_interfaces):
                    raise InspectionUnavailable("agent card points elsewhere")
                client = ClientFactory(ClientConfig(streaming=False, httpx_client=http)).create(
                    card
                )
                message = new_data_message(request.model_dump(), role=Role.ROLE_USER)
                message.message_id = message_id
                responses = [
                    r async for r in client.send_message(SendMessageRequest(message=message))
                ]
                task = responses[-1].task
            except InspectionUnavailable:
                raise
            except httpx.TransportError:
                raise
            except Exception as exc:  # noqa: BLE001 - SDK errors wrap transport errors
                if 401 in statuses or 403 in statuses:
                    raise InspectionUnavailable("unauthorised") from None
                if isinstance(exc.__cause__, httpx.TransportError):
                    raise exc.__cause__ from None
                raise InspectionUnavailable("protocol error") from None
        return self._result(request, task)

    @staticmethod
    def _result(request: InspectRequest, task) -> InspectResult:
        state = task.status.state
        if state == TaskState.TASK_STATE_INPUT_REQUIRED:
            raise ImageUnusable(request.image_id)
        if state == TaskState.TASK_STATE_REJECTED:
            raise InspectionUnavailable("request rejected")
        if state != TaskState.TASK_STATE_COMPLETED:
            raise InspectionUnavailable("inspection failed")
        try:
            data = [d for a in task.artifacts for d in get_data_parts(a.parts)]
            result = InspectResult.model_validate(data[0] if len(data) == 1 else None)
        except ValueError:
            raise InspectionUnavailable("malformed result") from None
        if (result.image_id, result.trace_id) != (request.image_id, request.trace_id):
            raise InspectionUnavailable("result is for another request")
        return result
