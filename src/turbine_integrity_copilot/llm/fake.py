from __future__ import annotations

from pydantic import BaseModel

from .base import Reply, Schema


class ScriptedLLM:
    """Returns queued values per schema, for offline tests. An exception value is raised."""

    def __init__(self, *values: BaseModel | Exception, tokens: int = 10) -> None:
        self._queue = list(values)
        self._tokens = tokens
        self.calls: list[tuple[str, str, str]] = []

    def generate(self, role: str, system: str, prompt: str, schema: type[Schema]) -> Reply[Schema]:
        self.calls.append((role, schema.__name__, prompt))
        if not self._queue:
            raise AssertionError(f"no scripted reply for {schema.__name__}")
        value = self._queue.pop(0)
        if isinstance(value, Exception):
            raise value
        if not isinstance(value, schema):
            raise AssertionError(f"expected {schema.__name__}, scripted {type(value).__name__}")
        return Reply(value, "scripted", self._tokens, self._tokens)
