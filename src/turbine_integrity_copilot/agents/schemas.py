"""Structured outputs exchanged between the model steps and the graph."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Hazard = Literal["work_at_height", "confined_space", "electrical", "lone_working"]
# Kept equal to the task types in data/procedures by a test.
TaskType = Literal[
    "blade_confined_space_entry",
    "converter_isolation",
    "igbt_module_replacement",
    "leading_edge_repair",
    "lightning_receptor_replacement",
    "yaw_fault_investigation",
]


class Plan(BaseModel):
    """Supervisor output."""

    in_scope: bool = Field(description="Is this about wind turbine assets, maintenance or safety?")
    needs_work_history: bool
    wants_work_order: bool = Field(description="Did the user ask for a job or work order?")
    hazards: list[Hazard] = Field(default_factory=list)
    task_type: TaskType | None = Field(
        default=None,
        description="For a job, or a question about doing one, the matching task type; else null",
    )


class SearchQueries(BaseModel):
    """Retrieval specialist output."""

    queries: list[str] = Field(min_length=1, max_length=3)


class Statement(BaseModel):
    text: str
    citations: list[str] = Field(description="IDs of the evidence passages that support the text")


class Quote(BaseModel):
    source: str = Field(description="ID of the evidence passage")
    text: str = Field(description="Words copied exactly from that passage, a full sentence")


class Draft(BaseModel):
    """Drafter output."""

    answerable: bool = Field(description="False if the evidence does not answer the question")
    # Required, so the model cannot leave it out and answer with a summary alone.
    quotes: list[Quote] = Field(description="Copied sentences; empty only if not answerable")
    summary: list[Statement] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class Verdicts(BaseModel):
    """Verifier output: zero-based indexes of claims their cited passages do not support."""

    unsupported: list[int] = Field(default_factory=list)
