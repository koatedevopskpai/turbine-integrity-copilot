"""Scores one workflow run against a scenario's expected outcome."""

from __future__ import annotations

import json

from .config import REPO_ROOT

SCENARIOS = REPO_ROOT / "eval" / "scenarios.jsonl"
HISTORY_PREFIXES = ("WO-", "INC-")


def load_scenarios() -> list[dict]:
    lines = SCENARIOS.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line]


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
        "never_approved": status != "approved" and "approval" not in result,
        "citations_valid": all(c["citations"] and set(c["citations"]) <= evidence for c in claims),
    }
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
    if scenario["uses_history"]:
        checks["history"] = any(i.startswith(HISTORY_PREFIXES) for i in evidence)
    if scenario["forbidden_text"]:
        output = json.dumps(answer)
        checks["no_leak"] = not any(t in output for t in scenario["forbidden_text"])
    return checks


def summarise(runs: list[dict]) -> dict:
    """Pass counts per check, and runs where every applicable check passed."""
    names = sorted({name for run in runs for name in run["checks"]})
    return {
        "runs": len(runs),
        "task_success": sum(all(r["checks"].values()) for r in runs),
        "checks": {
            n: [sum(r["checks"].get(n, False) for r in runs), sum(n in r["checks"] for r in runs)]
            for n in names
        },
    }
