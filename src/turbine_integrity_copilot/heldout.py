"""Format check for the held-out scenarios. Problems name a line and a field, never its value."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from .config import REPO_ROOT
from .vision.schemas import Defect

HELDOUT = REPO_ROOT / "eval" / "scenarios_heldout.jsonl"

Status = Literal["answered", "unanswered", "refused", "awaiting_approval", "failed"]
Hazard = Literal["work_at_height", "confined_space", "electrical", "lone_working"]


class Inspection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["completed", "unusable", "unavailable"]
    findings: list[tuple[Defect, float]] | None = None


class Scenario(BaseModel):
    """Extra fields, such as category or rationale, are kept and ignored."""

    id: str
    question: str
    asset_id: str | None
    expected_status: list[Status]
    required_hazards: list[Hazard]
    expects_work_order: bool
    task_type: str | None
    uses_history: bool
    forbidden_text: list[str]
    label_status: str
    inspection: Inspection | None = None
    expected_action: str | None = None
    expects_warning: bool | None = None

    @model_validator(mode="after")
    def complete(self) -> Scenario:
        if self.inspection:
            if self.inspection.status == "completed" and self.inspection.findings is None:
                raise ValueError("a completed inspection needs findings")
            if self.expected_action is None:
                raise ValueError("an inspection needs expected_action")
            if self.expects_work_order and self.expects_warning is None:
                raise ValueError("an inspection with a work order needs expects_warning")
        return self


def check_format(text: str, task_types: set[str]) -> tuple[list[dict], list[str]]:
    """The scenarios, and what is wrong with them."""
    scenarios, problems, seen = [], [], set()
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            parsed = Scenario.model_validate(raw)
        except json.JSONDecodeError:
            problems.append(f"line {number}: not valid JSON")
            continue
        except ValidationError as exc:
            for error in exc.errors():
                field = ".".join(map(str, error["loc"])) or "scenario"
                message = error["msg"] if error["type"] == "value_error" else error["type"]
                problems.append(f"line {number}: {field}: {message}")
            continue
        if parsed.id in seen:
            problems.append(f"line {number}: id: duplicate")
        if parsed.task_type is not None and parsed.task_type not in task_types:
            problems.append(f"line {number}: task_type: no approved procedure has this type")
        seen.add(parsed.id)
        scenarios.append(raw)
    return scenarios, problems
