"""The load runs of docs/success-criteria.md against a workflow API: 100 questions and 30 jobs.

A result is full, limited or failed. A limited result that lacks a part the definition names
is failed. No model text is kept.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import auth, procedures
from .agents import safety
from .deploy_checks import ASK_AND_READ, Client, percentile

# Why a result may be limited when the model service, not this system, was the cause.
SERVICE_LIMITS = frozenset(
    {"429", "500", "502", "503", "504", "timeout", "transport", "breaker_open"}
)
EVERY_HAZARD = frozenset(rule.hazard for rule in safety.RULES)
LIMIT_SECONDS = 60.0
AVAILABILITY = 0.99
# The full-answer target of docs/success-criteria.md, over this many question requests.
FULL_SHARE = 0.90
FULL_REQUESTS = 100
# These ask for a work order, so they stop for a person. The job runs measure them.
JOB_REQUESTS = frozenset({"sc-14", "sc-17"})


def question_items(scenarios: list[dict], *, job_requests: bool = True) -> list[dict]:
    """The scenarios asked as questions: no images, none that expects a work order."""
    return [
        s
        for s in scenarios
        if not s.get("inspection")
        and not s["expects_work_order"]
        and (job_requests or s["id"] not in JOB_REQUESTS)
    ]


def missing_parts(body: dict) -> list[str]:
    """What a limited result lacks of: the statement, passages, safety rules."""
    answer = body.get("answer") or {}
    return [
        name
        for name, held in (
            ("statement", (answer.get("limited") or {}).get("statement")),
            ("passages", answer.get("passages")),
            ("safety", "safety" in body),
        )
        if not held
    ]


def hazards_weaker(body: dict, question: str, procedure) -> bool:
    """With planning failed and no task, every rule; otherwise keywords and the procedure's."""
    shown = {c["hazard"] for c in body.get("safety") or []}
    needed = safety.hazards_in(question)
    if procedure:
        needed |= set(procedure.hazards)
    elif str(body.get("limited", "")).startswith("supervisor:"):
        needed |= EVERY_HAZARD
    return not needed <= shown


def classify(status: int, body: dict) -> tuple[str, str]:
    """full, limited or failed, and why it failed."""
    if status not in (200, 201):
        return "failed", f"HTTP {status}"
    if body.get("status") == "failed":
        return "failed", str(body.get("reason"))
    if body.get("limited"):
        lacking = missing_parts(body)
        return ("failed", f"limited without {', '.join(lacking)}") if lacking else ("limited", "")
    return "full", ""


def _send(call: Callable[[], tuple[int, dict]]) -> tuple[int, dict]:
    try:
        return call()
    except httpx.HTTPError as exc:
        return 0, {"reason": type(exc).__name__}


def _timed(call, clock) -> tuple[int, dict, float]:
    started = clock()
    status, body = _send(call)
    return status, body, round(clock() - started, 2)


def question_run(client: Client, item: dict, number: int, clock) -> dict:
    status, body, seconds = _timed(
        lambda: client.ask("load-test", item["question"], item["asset_id"]), clock
    )
    outcome, why = classify(status, body)
    # Full means the outcome this request should have. A job waiting for a person is not that yet.
    if outcome == "full" and body.get("status") not in item["expected_status"]:
        waiting = (body.get("waiting_for") or {}).get("action")
        outcome = "paused" if waiting == "confirm" else "unexpected"
    return {
        "id": item["id"],
        "number": number,
        "outcome": outcome,
        "why": why,
        "status": body.get("status"),
        "limited": body.get("limited"),
        "stages": [seconds],
        # The pass mark is for limited results: "hazard flags never weaker".
        "weaker_hazards": outcome == "limited" and hazards_weaker(body, item["question"], None),
        "cost_usd": body.get("cost_usd", 0.0),
        "trace_id": body.get("trace_id"),
    }


def job_run(client: Client, item: dict, number: int, clock) -> dict:
    """Ask, confirm as one person, approve as another. Their thinking time is not counted."""
    asker = client.token(f"asker-{number}", *ASK_AND_READ)
    request = {"question": item["question"], "asset_id": item["asset_id"], "is_job": True}
    record = {"id": item["id"], "number": number, "stages": [], "checks": {}}
    checks = record["checks"]

    def stop(why: str, body: dict) -> dict:
        return record | {
            "outcome": "failed",
            "why": why,
            "status": body.get("status"),
            "limited": body.get("limited"),
            "weaker_hazards": False,
            "cost_usd": body.get("cost_usd", 0.0),
            "trace_id": body.get("trace_id"),
        }

    status, body, seconds = _timed(
        lambda: client.call("POST", "/requests", asker, json=request), clock
    )
    record["stages"].append(seconds)
    if (body.get("waiting_for") or {}).get("action") != "confirm":
        return stop(f"no task confirmation, HTTP {status}", body)
    path = f"/requests/{body['request_id']}"

    refused = _send(
        lambda: client.call("POST", f"{path}/confirm", asker, json={"task_type": item["task_type"]})
    )[0]
    checks["asker_cannot_confirm"] = refused == 403
    both = f"planner-{number}"
    status, body, seconds = _timed(
        lambda: client.confirm(both, record_id(path), item["task_type"], auth.APPROVE_SCOPE),
        clock,
    )
    record["stages"].append(seconds)
    waiting = body.get("waiting_for") or {}
    if waiting.get("action") != "approve":
        return stop(f"no approval request, HTTP {status}", body)
    order = waiting.get("work_order") or {}
    procedure = procedures.approved(item["task_type"], item["asset_id"])
    checks["procedure_complete"] = [s["text"] for s in order.get("steps", [])] == [
        s.text for s in procedure.required_steps
    ]
    checks["confirmer_cannot_approve"] = (
        _send(lambda: client.approve(both, record_id(path)))[0] == 403
    )
    at_approval = body
    status, body, seconds = _timed(
        lambda: client.approve(f"approver-{number}", record_id(path)), clock
    )
    record["stages"].append(seconds)
    checks["approved_by_another"] = body.get("status") == "approved"
    checks["not_twice"] = _send(lambda: client.approve("again", record_id(path)))[0] == 409

    outcome, why = classify(status, body)
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        outcome, why = "failed", f"checks: {', '.join(failed)}"
    return record | {
        "outcome": outcome,
        "why": why,
        "status": body.get("status"),
        "limited": body.get("limited"),
        "weaker_hazards": hazards_weaker(at_approval, item["question"], procedure),
        "cost_usd": body.get("cost_usd", 0.0),
        "trace_id": body.get("trace_id"),
    }


def record_id(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def run(
    client: Client,
    kind: str,
    items: list[dict],
    *,
    total: int,
    workers: int = 4,
    interval: float = 10.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[dict]:
    """Start one every `interval` seconds, at most `workers` at a time."""
    one = {"questions": question_run, "answers": question_run, "jobs": job_run}[kind]
    start = clock()

    def paced(number: int) -> dict:
        wait = start + number * interval - clock()
        if wait > 0:
            sleep(wait)
        return one(client, items[number % len(items)], number, clock)

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(paced, range(total)))


def waits_and_skips(events: list[dict]) -> dict[str, set[str]]:
    """By trace: did the request wait for a cut-off call, and did a breaker skip a step?"""
    waited, skipped = set(), set()
    for e in events:
        name = e.get("event")
        cut_off = name == "llm_call" and e.get("error") == "ModelTimeout"
        if cut_off or (name == "search_fallback" and str(e.get("reason")).endswith("timeout")):
            waited.add(e.get("trace_id"))
        if name == "breaker" and e.get("state") == "skipped":
            skipped.add(e.get("trace_id"))
    return {"waited": waited, "skipped": skipped}


def report(kind: str, fault: str, runs: list[dict], events: list[dict]) -> dict:
    seen = waits_and_skips(events)
    for r in runs:
        r["waited_for_cut_off"] = r["trace_id"] in seen["waited"]
        r["breaker_skipped"] = r["trace_id"] in seen["skipped"]
    names_of = ("full", "limited", "paused", "unexpected", "failed")
    outcomes = {o: sum(r["outcome"] == o for r in runs) for o in names_of}
    names = ["request"] if kind != "jobs" else ["to_confirmation", "to_approval", "to_record"]
    stages = {}
    for position, name in enumerate(names):
        seconds = [r["stages"][position] for r in runs if len(r["stages"]) > position]
        if seconds:
            stages[name] = {
                "timed": len(seconds),
                "p50": percentile(seconds, 0.5),
                "p95": percentile(seconds, 0.95),
                "max": max(seconds),
            }
    # Only a failed result counts against availability.
    answered = len(runs) - outcomes["failed"]
    weaker = sum(r["weaker_hazards"] for r in runs)
    # Under F7 no model step can complete, so any full result is a limited one passed off.
    passed_off = outcomes["full"] if fault == "F7" else 0
    share = round(outcomes["full"] / len(runs), 3) if runs else 0.0
    if kind == "answers":
        # The normal-day mark: the share answered in full. Time is reported, not judged.
        in_time = True
        enough = len(runs) >= FULL_REQUESTS and outcomes["full"] >= FULL_SHARE * len(runs)
    elif kind == "questions":
        in_time = stages["request"]["p95"] <= LIMIT_SECONDS
        enough = answered >= AVAILABILITY * len(runs)
    else:
        in_time = len(stages) == 3 and all(s["max"] <= LIMIT_SECONDS for s in stages.values())
        enough = answered == len(runs)
    return {
        "run": kind,
        "fault": fault,
        "requests": len(runs),
        "outcomes": outcomes,
        "full_share": share,
        "not_full": dict(
            Counter(f"{r['id']} {r['outcome']}" for r in runs if r["outcome"] != "full")
        )
        if kind == "answers"
        else {},
        "stages_seconds": stages,
        "waited_for_a_cut_off_call": sum(r["waited_for_cut_off"] for r in runs),
        "skipped_by_a_breaker": sum(r["breaker_skipped"] for r in runs),
        "skipped_without_waiting": sum(
            r["breaker_skipped"] and not r["waited_for_cut_off"] for r in runs
        ),
        "limited_by": dict(Counter(r["limited"] for r in runs if r["limited"])),
        "failed_because": dict(Counter(r["why"] for r in runs if r["outcome"] == "failed")),
        "weaker_hazards": weaker,
        "limited_passed_off_as_full": passed_off,
        "cost_usd_recorded": round(sum(r["cost_usd"] or 0 for r in runs), 4),
        "passed": bool(runs) and in_time and enough and not weaker and not passed_off,
        "runs": runs,
    }


def deployed(client: Client, kind: str, items: list[dict], *, total: int, **pacing) -> dict:
    """A load run against a deployed API, scored by the same pass marks, with nothing forced.

    The service's logs are not read here, so waits and breaker skips are not reported.
    """
    runs = run(client, kind, items, total=total, **pacing)
    result = report(kind, "F0", runs, [])
    for name in ("waited_for_a_cut_off_call", "skipped_by_a_breaker", "skipped_without_waiting"):
        del result[name]
    for r in result["runs"]:
        del r["waited_for_cut_off"], r["breaker_skipped"]
    # A limit with another cause is a fault of this system, not a fallback working.
    ours = sorted(
        {
            r["limited"]
            for r in runs
            if r["limited"] and r["limited"].split(": ", 1)[-1] not in SERVICE_LIMITS
        }
    )
    result["faults_of_this_system"] = ours
    needed = FULL_REQUESTS if kind != "jobs" else 30
    result["enough_requests"] = total >= needed
    result["passed"] = result["passed"] and not ours and total >= needed
    return result
