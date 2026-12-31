"""The forced failures of docs/success-criteria.md, injected at the model service's client.

Everything above the client runs as it does in service: the retry policy, the time budget, the
circuit breakers, the fallbacks and the API. The fault definitions are fixed there.
"""

from __future__ import annotations

import random
import statistics
import threading
import time
from collections.abc import Callable

from turbine_integrity_copilot.agents.schemas import Draft, Plan, SearchQueries, Verdicts
from turbine_integrity_copilot.cost import cost_usd
from turbine_integrity_copilot.llm import retry
from turbine_integrity_copilot.retrieval.embeddings import EmbeddingCache

FAULTS = {
    "F0": "nothing is forced to fail",
    "F1": "every drafter call times out",
    "F2": "every verifier call times out",
    "F3": "every large-model call returns 429",
    "F4": "every large-model call returns 504",
    "F5": "the planning call fails",
    "F6": "the embedding call fails",
    "F7": "every model call fails",
    "F8": "a drafter call succeeds after the time left has run out",
    "F9": "a third of drafter calls fail",
}
# Only here can no call reach the service, so only here is a run certain to cost nothing.
FREE = frozenset({"F7"})
STEPS = {Plan: "planning", SearchQueries: "queries", Draft: "drafter", Verdicts: "verifier"}
LARGE = frozenset({"drafter", "verifier"})
QUERY_PREFIX = "task: search result"
SEED = 20261231
HANG_SECONDS = 300.0


class Injected(RuntimeError):
    """A forced failure that carries a status code, as the service's errors do."""

    def __init__(self, code: int) -> None:
        super().__init__(f"injected {code}")
        self.code = code


class NotAllowed(RuntimeError):
    """A call would have reached the paid service in a run that must not."""


class SpendCapReached(RuntimeError):
    """The run's spending limit is used up, so no further call is made."""


class FaultyClient:
    """Stands where the Google client stands. `real` answers whatever the fault leaves alone."""

    def __init__(
        self,
        fault: str,
        real=None,
        *,
        hang: float = HANG_SECONDS,
        late: float = 61.0,
        seed: int = SEED,
        cap_usd: float | None = None,
    ) -> None:
        if fault not in FAULTS:
            raise ValueError(f"unknown fault: {fault}")
        self.fault, self.real, self.hang, self.late = fault, real, hang, late
        self.models = self
        self._random = random.Random(seed)
        self._lock = threading.Lock()
        self._block: list[bool] = []
        self._released = threading.Event()
        self.cap_usd, self.spent_usd, self.cap_reached = cap_usd, 0.0, False
        self.forced: dict[str, int] = {}
        # What the service did by itself: calls, errors by status and seconds, for each step.
        self._service: dict[str, dict] = {}

    def release(self) -> None:
        """Let hung calls end, so that a test does not leave threads waiting."""
        self._released.set()

    def _hang(self, step: str):
        with self._lock:
            self.forced[step] = self.forced.get(step, 0) + 1
        self._released.wait(self.hang)
        raise TimeoutError("injected hang")

    def _one_in_three(self) -> bool:
        """Exactly one of every three drafter calls, at a position chosen by the seed."""
        with self._lock:
            if not self._block:
                chosen = self._random.randrange(3)
                self._block = [position == chosen for position in range(3)]
            return self._block.pop(0)

    def _real(self, step: str, model: str, call: Callable):
        if self.real is None:
            raise NotAllowed("this run may not call the model service")
        with self._lock:
            if self.cap_usd is not None and self.spent_usd >= self.cap_usd:
                self.cap_reached = True
                raise SpendCapReached("spending limit reached")
            seen = self._service.setdefault(step, {"calls": 0, "errors": {}, "seconds": []})
            seen["calls"] += 1
        started = time.monotonic()
        try:
            response = call(self.real.models)
        except Exception as exc:
            with self._lock:
                status = retry.status_of(exc)
                seen["errors"][status] = seen["errors"].get(status, 0) + 1
            raise
        usage = getattr(response, "usage_metadata", None)
        cost = None
        if usage:
            # An embedding reply carries usage of another shape, without these counts.
            read, written, thought = (
                getattr(usage, field, 0) or 0
                for field in (
                    "prompt_token_count",
                    "candidates_token_count",
                    "thoughts_token_count",
                )
            )
            name = getattr(response, "model_version", None) or model
            cost = cost_usd(name, read, written + thought)
        with self._lock:
            # Counted when the call returns, also if the request had stopped waiting for it.
            seen["seconds"].append(time.monotonic() - started)
            self.spent_usd += cost or 0.0
        return response

    def service_report(self) -> dict:
        with self._lock:
            return {
                step: {
                    "calls": seen["calls"],
                    "returned": len(seen["seconds"]),
                    "errors": dict(seen["errors"]),
                    "median_seconds": round(statistics.median(seen["seconds"]), 1)
                    if seen["seconds"]
                    else None,
                    "max_seconds": round(max(seen["seconds"]), 1) if seen["seconds"] else None,
                }
                for step, seen in self._service.items()
            }

    def generate_content(self, *, model, contents, config):
        step = STEPS.get(config.response_schema, "other")
        fault = self.fault
        if (
            fault == "F7"
            or (fault == "F1" and step == "drafter")
            or (fault == "F2" and step == "verifier")
            or (fault == "F9" and step == "drafter" and self._one_in_three())
        ):
            self._hang(step)
        if fault in ("F3", "F4") and step in LARGE:
            raise Injected(429 if fault == "F3" else 504)
        if fault == "F5" and step == "planning":
            raise Injected(503)
        if fault == "F8" and step == "drafter":
            self._released.wait(self.late)
        return self._real(
            step,
            model,
            lambda m: m.generate_content(model=model, contents=contents, config=config),
        )

    def embed_content(self, *, model, contents, config):
        if self.fault == "F7":
            self._hang("embedding")
        if self.fault == "F6":
            raise Injected(503)
        return self._real(
            "embedding",
            model,
            lambda m: m.embed_content(model=model, contents=contents, config=config),
        )


class QueriesAlwaysAsked(EmbeddingCache):
    """Passages come from the committed cache; a query is always sent, so it can fail."""

    def get_many(self, texts):
        if all(t.startswith(QUERY_PREFIX) for t in texts):
            import numpy as np

            return np.stack([self._unit(t) for t in texts])
        return super().get_many(texts)
