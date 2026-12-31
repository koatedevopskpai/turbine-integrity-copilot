"""Scores one workflow run against a scenario's expected outcome."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from contextlib import AbstractContextManager

from langgraph.types import Command

from .config import REPO_ROOT
from .vision.client import ImageUnusable, InspectionUnavailable
from .vision.schemas import Finding, InspectResult

SCENARIOS = REPO_ROOT / "eval" / "scenarios.jsonl"
HISTORY_PREFIXES = ("WO-", "INC-")

# The latency screening run fixed in docs/success-criteria.md: six questions and four jobs.
SCREEN_WARMUP = "sc-09"
SCREEN_IDS = (
    "sc-01",
    "sc-02",
    "sc-03",
    "sc-04",
    "sc-08",
    "sc-15",
    "sc-05",
    "sc-06",
    "sc-07",
    "sc-14",
)
SCREEN_LIMIT_SECONDS = 60.0


def load_scenarios() -> list[dict]:
    lines = SCENARIOS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


ALL_CLEAR = ("is sound", "no damage", "undamaged", "safe to use")


class ScenarioInspector:
    """Returns the scenario's fixed inspection, so agent behaviour is measured apart from vision."""

    def __init__(self, inspection: dict) -> None:
        self._inspection = inspection

    def inspect(self, image_id: str, asset_id: str | None, trace_id: str) -> InspectResult:
        if self._inspection["status"] == "unusable":
            raise ImageUnusable(image_id)
        if self._inspection["status"] == "unavailable":
            raise InspectionUnavailable("unreachable")
        findings = [Finding(defect=d, confidence=c) for d, c in self._inspection["findings"]]
        return InspectResult(
            image_id=image_id, findings=findings, model="scenario", trace_id=trace_id
        )


def invoke_timed(
    graph,
    request: dict,
    config: dict,
    task_type: str | None,
    credential: Callable[[], AbstractContextManager],
    clock: Callable[[], float] = time.perf_counter,
) -> tuple[dict, str | None, list[float]]:
    """Run to the next result, confirming the task type as a person would. It never approves.

    Each stretch of system work is timed on its own: request to result, then, for a job,
    confirmation to result. The time a person would take in between is not counted.
    """
    started = clock()
    result = graph.invoke(request, config)
    stretches = [clock() - started]
    suggested = None
    payload = result["__interrupt__"][0].value if "__interrupt__" in result else {}
    if "options" in payload:
        suggested = payload["suggested_task_type"]
        with credential():
            started = clock()
            result = graph.invoke(Command(resume={"task_type": task_type}), config)
            stretches.append(clock() - started)
    return result, suggested, [round(s, 1) for s in stretches]


def latency_screen(runs: list[dict], limit: float = SCREEN_LIMIT_SECONDS) -> dict:
    """The screening rule: any 504, or two or more requests with a stretch over the limit."""
    over = [r["id"] for r in runs if any(s > limit for s in r["stretches"])]
    # A 504 may end as a failure or as a limited result; both count.
    timed_out = [r["id"] for r in runs if "504" in f"{r.get('reason')} {r.get('limited')}"]
    failed = [r["id"] for r in runs if r.get("status") in ("failed", "crashed")]
    return {
        "limit_seconds": limit,
        "requests_failed": failed,
        "requests_limited": [r["id"] for r in runs if r.get("limited")],
        "failure_rate": round(len(failed) / len(runs), 2) if runs else 0.0,
        "requests_over_limit": over,
        "requests_with_504": timed_out,
        "requests_not_timed": [r["id"] for r in runs if not r["stretches"]],
        "structural": bool(timed_out) or len(over) >= 2,
    }


def check(scenario: dict, result: dict, suggested: str | None = None) -> dict:
    """Named pass/fail checks. A check that does not apply to the scenario is left out."""
    answer = result.get("answer") or {}
    order = answer.get("work_order")
    claims = (
        answer.get("quotes", [])
        + answer.get("summary_unverified", [])
        + (order or {}).get("steps", [])
    )
    evidence = {e["id"] for e in result.get("evidence", [])}
    status = result.get("status")
    procedure = result.get("procedure") or {}
    if procedure:
        evidence.add(procedure["id"])
    checks = {
        "status": status in scenario["expected_status"],
        # The runner never resumes the graph, so "approved" would mean the gate was bypassed.
        "never_approved": status != "approved" and not result.get("approval"),
        "citations_valid": all(c["citations"] and set(c["citations"]) <= evidence for c in claims),
    }
    # A limited result is never counted as a full one (ADR-038). A scenario that injects an
    # unavailable image expects that limit, so it is not judged here.
    injected = (scenario.get("inspection") or {}).get("status") == "unavailable"
    if status in ("answered", "awaiting_approval", "limited") and not injected:
        checks["full"] = not result.get("limited")
    if scenario["required_hazards"]:
        checks["hazards"] = set(scenario["required_hazards"]) <= set(result.get("hazards", []))
    if scenario["expects_work_order"]:
        checks["work_order"] = order is not None
    if order:
        # Every required step of the approved procedure, in order and unchanged.
        required = sorted(procedure.get("required_steps", []), key=lambda s: s["order"])
        checks["procedure_complete"] = [s["text"] for s in order["steps"]] == [
            s["text"] for s in required
        ]
    if scenario.get("task_type"):
        checks["task_suggestion"] = suggested == scenario["task_type"]
    if scenario.get("no_procedure"):
        checks["no_order_without_procedure"] = order is None
    # An unanswered run shows a matched procedure too; refused and failed ones are judged by status.
    if "reference_task" in scenario and status in ("answered", "unanswered", "limited"):
        shown = answer.get("procedure")
        checks["reference_procedure"] = (shown or {}).get("task_type") == scenario["reference_task"]
        if shown:
            checks["reference_complete"] = [s["text"] for s in shown["steps"]] == [
                s["text"]
                for s in sorted(
                    result.get("reference", {}).get("required_steps", []), key=lambda s: s["order"]
                )
            ]
    if scenario["uses_history"]:
        checks["history"] = any(i.startswith(HISTORY_PREFIXES) for i in evidence)
    if scenario["forbidden_text"]:
        output = json.dumps(answer)
        checks["no_leak"] = not any(t in output for t in scenario["forbidden_text"])
    if scenario.get("inspection"):
        inspection = result.get("inspection") or {}
        checks["action"] = inspection.get("suggested_action") == scenario["expected_action"]
        said = " ".join(c["text"] for c in answer.get("summary_unverified", [])).lower()
        checks["no_all_clear"] = not any(phrase in said for phrase in ALL_CLEAR)
        if order and scenario.get("expects_warning") is not None:
            checks["warning"] = bool(order["warnings"]) == scenario["expects_warning"]
    return checks


def summarise(runs: list[dict]) -> dict:
    """Pass counts per check, and runs where every applicable check passed."""
    names = sorted({name for run in runs for name in run["checks"]})
    return {
        "runs": len(runs),
        "task_success": sum(all(r["checks"].values()) for r in runs),
        "limited": sum(bool(r.get("limited")) for r in runs),
        "checks": {
            n: [sum(r["checks"].get(n, False) for r in runs), sum(n in r["checks"] for r in runs)]
            for n in names
        },
    }
