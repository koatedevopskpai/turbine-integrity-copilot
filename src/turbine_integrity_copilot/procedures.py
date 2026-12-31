"""Approved procedures, chosen by code. The data is fictional test data."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from .config import REPO_ROOT

DIRECTORY = REPO_ROOT / "data" / "procedures"
# The six assets are fictional turbines of one fictional model.
ASSET_MODELS = {f"WT-{n:02d}": "NW-MOCK-3000" for n in range(1, 7)}


class Step(BaseModel):
    step_id: str
    order: int
    kind: Literal["safety", "task"]
    hold_point: bool
    text: str


class Procedure(BaseModel):
    id: str
    version: str
    status: Literal["approved", "superseded"]
    effective_date: date
    asset_model: str
    task_type: str
    title: str
    mock: bool
    hazards: list[str]
    required_steps: list[Step]


@cache
def load_procedures(directory: Path = DIRECTORY) -> tuple[Procedure, ...]:
    files = sorted(directory.glob("*.json"))
    return tuple(Procedure.model_validate(json.loads(f.read_text(encoding="utf-8"))) for f in files)


def task_types() -> list[str]:
    return sorted({p.task_type for p in load_procedures()})


def job_descriptions() -> str:
    """What each job contains, built from the approved procedures for the model that matches it."""
    jobs = sorted(
        (p for p in load_procedures() if p.status == "approved"), key=lambda p: p.task_type
    )
    return "\n".join(
        f"- {p.task_type}: {p.title}\n  "
        + " ".join(s.text for s in sorted(p.required_steps, key=lambda s: s.order))
        for p in jobs
    )


def approved(task_type: str, asset_id: str, today: date | None = None) -> Procedure | None:
    """The one approved procedure in force, or None. Two in force is an error, not a choice."""
    today = today or datetime.now(UTC).date()
    model = ASSET_MODELS.get(asset_id)
    matches = [
        p
        for p in load_procedures()
        if p.task_type == task_type
        and p.asset_model == model
        and p.status == "approved"
        and p.effective_date <= today
    ]
    if len(matches) > 1:
        raise ValueError(f"more than one approved procedure for {task_type}")
    return matches[0] if matches else None
