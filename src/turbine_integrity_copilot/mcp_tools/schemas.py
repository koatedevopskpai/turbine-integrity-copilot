"""What the tools return. The client validates against the same types."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FoundPassage(Result):
    chunk_id: str
    doc_id: str
    collection: str
    doc_type: str
    topic: str
    title: str
    locator: str
    licence: str
    text: str
    asset_id: str | None = None
    date: str | None = None
    score: float


class Passages(Result):
    results: list[FoundPassage]


class SafetyRule(Result):
    hazard: str
    constraint: str
    doc_id: str
    quote: str


class SafetyPolicy(Result):
    hazards: list[str]
    rules: list[SafetyRule]


class ProcedureStep(Result):
    step_id: str
    order: int
    kind: str
    hold_point: bool
    text: str


class ApprovedProcedure(Result):
    found: bool
    procedure_id: str | None = None
    version: str | None = None
    mock: bool | None = None
    steps: list[ProcedureStep] = []
