from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

Schema = TypeVar("Schema", bound=BaseModel)


@dataclass(frozen=True)
class Reply[Schema]:
    value: Schema
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    # The part of output_tokens the model spent reasoning.
    reasoning_tokens: int = 0


class OutputTruncated(RuntimeError):
    """The model hit its output limit, so the reply is incomplete."""

    def __init__(self, finish_reason: str, output_tokens: int) -> None:
        super().__init__(f"{finish_reason} after {output_tokens} output tokens")
        self.finish_reason, self.output_tokens = finish_reason, output_tokens


class LLM(Protocol):
    def generate(self, role: str, system: str, prompt: str, schema: type[Schema]) -> Reply[Schema]:
        """Return output validated against `schema`, or raise."""
        ...
