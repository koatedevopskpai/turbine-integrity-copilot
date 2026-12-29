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


class LLM(Protocol):
    def generate(self, role: str, system: str, prompt: str, schema: type[Schema]) -> Reply[Schema]:
        """Return output validated against `schema`, or raise."""
        ...
