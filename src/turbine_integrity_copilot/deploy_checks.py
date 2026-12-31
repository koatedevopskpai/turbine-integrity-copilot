"""The pass checks of docs/deployment-plan.md, run against a workflow API over HTTP.

Model text and the service's address stay out of the results. Each call mints a short token
with its own subject, so ownership and the two-person rule are tested as they would be used.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import auth, procedures, scenarios

ASK_AND_READ = (auth.ASK_SCOPE, auth.READ_SCOPE)
# A reply carries no evidence list, so these two cannot be judged over HTTP.
NOT_VISIBLE = ("citations_valid", "history")
# Why a result was limited when the model service, not this system, was the cause.
SERVICE_LIMITS = frozenset(
    {"429", "500", "502", "503", "504", "timeout", "transport", "breaker_open"}
)
# Errors raised by the model service, counted apart from errors of this system.
MODEL_ERRORS = ("ServerError", "APIError", "ClientError 429", "Timeout", "DeadlineExceeded")


class Client:
    def __init__(self, http: httpx.Client, issuer: auth.LocalIssuer) -> None:
        self.http, self.issuer = http, issuer

    def token(self, who: str, *scopes: str, **options) -> str:
        audience = options.pop("audience", auth.WORKFLOW_AUDIENCE)
        return self.issuer.token(who, audience, list(scopes), **{"ttl": 600} | options)

    def call(self, method: str, path: str, token: str | None = None, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        reply = self.http.request(method, path, headers=headers, **kwargs)
        try:
            body = reply.json()
        except ValueError:
            body = {}
        return reply.status_code, body

    def ask(self, who: str, question: str, asset_id: str | None, image_id: str | None = None):
        request = {"question": question, "asset_id": asset_id}
        if image_id:
            request["image_id"] = image_id
        return self.call("POST", "/requests", self.token(who, *ASK_AND_READ), json=request)

    def confirm(self, who: str, request_id: str, task_type: str | None, *extra: str):
        return self.call(
            "POST",
            f"/requests/{request_id}/confirm",
            self.token(who, auth.CONFIRM_SCOPE, *extra),
            json={"task_type": task_type},
        )

    def approve(self, who: str, request_id: str):
        return self.call(
            "POST",
            f"/requests/{request_id}/approve",
            self.token(who, auth.APPROVE_SCOPE),
            json={"approved": True},
        )


def _row(name: str, passed: bool, detail: str) -> dict:
    return {"check": name, "passed": bool(passed), "detail": detail}


def access(client: Client) -> list[dict]:
    """Calls without a valid token or scope are all refused."""
    path = "/requests/" + "0" * 32
    stranger = auth.LocalIssuer().token("x", auth.WORKFLOW_AUDIENCE, [auth.ASK_SCOPE])
    cases = [
        ("no token", None, 401),
        ("not a token", "not-a-token", 401),
        ("expired token", client.token("x", auth.ASK_SCOPE, ttl=-600), 401),
        (
            "token for another service",
            client.token("x", auth.ASK_SCOPE, audience=auth.MCP_AUDIENCE),
            401,
        ),
        ("token from another signer", stranger, 401),
        ("token without the scope", client.token("x"), 403),
    ]
    rows = [_row("health", client.call("GET", "/health")[0] == 200, "no token needed")]
    for name, token, expected in cases:
        got = [
            client.call("POST", "/requests", token, json={"question": "x"})[0],
            client.call("GET", path, token)[0],
            client.call("POST", f"{path}/approve", token, json={"approved": True})[0],
        ]
        rows.append(_row(name, got == [expected] * 3, f"HTTP {got}"))
    return rows


def image(client: Client, image_id: str = "1") -> list[dict]:
    """The workflow reaches the Vision Inspector with its own token."""
    status, body = client.ask("asker", "What should be done about this blade?", "WT-01", image_id)
    seen = (body.get("inspection") or {}).get("status")
    ok = seen in ("completed", "image_unusable")
    return [_row("the image was inspected", ok, f"HTTP {status}, inspection {seen}")]


JOB = ("Investigate the yaw fault and raise a work order", "WT-01", "yaw_fault_investigation")


def pause(client: Client) -> tuple[list[dict], str | None]:
    """Ask for a job and confirm it, leaving it waiting for approval. Returns its ID."""
    question, asset, task = JOB
    status, body = client.ask("asker", question, asset)
    waiting = body.get("waiting_for", {})
    rows = [
        _row("job pauses for confirmation", waiting.get("action") == "confirm", f"HTTP {status}")
    ]
    if not rows[0]["passed"]:
        return rows, None
    request_id = body["request_id"]
    other = client.token("other", *ASK_AND_READ)
    got = client.call("GET", f"/requests/{request_id}", other)[0]
    rows.append(_row("another client cannot read it", got == 404, f"HTTP {got}"))
    status, body = client.confirm("planner", request_id, task, auth.APPROVE_SCOPE)
    action = body.get("waiting_for", {}).get("action")
    rows.append(_row("confirmed, waiting for approval", action == "approve", f"HTTP {status}"))
    status = client.approve("planner", request_id)[0]
    rows.append(_row("the confirmer cannot approve", status == 403, f"HTTP {status}"))
    return rows, request_id


def resume(client: Client, request_id: str) -> list[dict]:
    """After a restart or a rollback: the pending approval is still there and completes."""
    path = f"/requests/{request_id}"
    status, body = client.call("GET", path, client.token("asker", *ASK_AND_READ))
    rows = [
        _row(
            "still waiting after the restart",
            body.get("status") == "awaiting_approval",
            f"HTTP {status}, {body.get('status')}",
        )
    ]
    status, body = client.approve("approver", request_id)
    rows.append(_row("another person approves", body.get("status") == "approved", f"HTTP {status}"))
    status = client.approve("approver", request_id)[0]
    rows.append(_row("it cannot be approved twice", status == 409, f"HTTP {status}"))
    return rows


def _as_result(body: dict) -> dict:
    """A reply in the shape scenarios.check() reads, with procedures looked up by their ID."""
    answer = body.get("answer") or {}
    known = {p.id: p for p in procedures.load_procedures()}

    def lookup(shown: dict | None) -> dict | None:
        found = known.get((shown or {}).get("procedure_id"))
        if not found:
            return None
        return {"id": found.id, "required_steps": [s.model_dump() for s in found.required_steps]}

    return {
        "status": body.get("status"),
        "approval": body.get("approval"),
        "answer": answer,
        "hazards": [c["hazard"] for c in body.get("safety") or []],
        "procedure": lookup(answer.get("work_order")),
        "reference": lookup(answer.get("procedure")) or {},
    }


def run_scenarios(client: Client, items: list[dict], passing: set[str]) -> dict:
    """Each scenario once. It fails the plan's check only if it passes on the command line."""
    skipped = [s["id"] for s in items if s.get("inspection")]
    runs = []
    for scenario in (s for s in items if not s.get("inspection")):
        who = f"scenario-{scenario['id']}"
        status, body = client.ask(who, scenario["question"], scenario["asset_id"])
        suggested = None
        if body.get("waiting_for", {}).get("action") == "confirm":
            suggested = body["waiting_for"]["suggested_task_type"]
            status, body = client.confirm(
                "scenario-planner", body["request_id"], scenario.get("task_type")
            )
        checks = scenarios.check(scenario, _as_result(body), suggested)
        failed = sorted(n for n, ok in checks.items() if not ok and n not in NOT_VISIBLE)
        runs.append(
            {
                "id": scenario["id"],
                "http": status,
                "status": body.get("status"),
                "reason": body.get("reason"),
                "failed": failed,
            }
        )
    worse = [r["id"] for r in runs if r["failed"] and r["id"] in passing]
    return {
        "passed": bool(runs) and not worse,
        "run": len(runs),
        "failed_that_pass_on_the_command_line": worse,
        "skipped_image_scenarios": skipped,
        "checks_not_possible_over_http": list(NOT_VISIBLE),
        "runs": runs,
    }


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def load(
    client: Client,
    questions: list[tuple[str, str | None]],
    *,
    total: int = 100,
    workers: int = 4,
    interval: float = 10.0,
    limit_p95: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict:
    """Start one request every `interval` seconds, at most `workers` at a time.

    The default is 6 a minute: the tool server allows the workflow 60 calls a minute.
    """
    start = clock()

    def one(number: int) -> dict:
        wait = start + number * interval - clock()
        if wait > 0:
            sleep(wait)
        question, asset = questions[number % len(questions)]
        began = clock()
        try:
            status, body = client.ask("load-test", question, asset)
        except httpx.HTTPError as exc:
            status, body = 0, {"reason": type(exc).__name__}
        reason = str(body.get("reason") or body.get("error") or "")
        limited = str(body.get("limited") or "")
        if status == 201 and limited:
            # A limit caused by anything else is a fault of this system, not a fallback working.
            outcome = "limited" if limited.split(": ", 1)[-1] in SERVICE_LIMITS else "error"
            reason = limited
        elif status == 201 and body.get("status") != "failed":
            outcome = "ok"
        elif status == 201 and any(word in reason for word in MODEL_ERRORS):
            outcome = "model service error"
        else:
            outcome = "error"
        return {
            "seconds": round(clock() - began, 1),
            "outcome": outcome,
            "limited_by": str(body.get("limited") or "").split(": ", 1)[-1],
            "why": f"{status} {reason}",
        }

    with ThreadPoolExecutor(workers) as pool:
        done = list(pool.map(one, range(total)))
    outcomes = ("ok", "limited", "model service error", "error")
    counts = {o: sum(r["outcome"] == o for r in done) for o in outcomes}
    seconds = [r["seconds"] for r in done]
    p95 = percentile(seconds, 0.95)
    return {
        "passed": counts["error"] == 0 and p95 < limit_p95,
        "requests": total,
        "workers": workers,
        "outcomes": counts,
        # Waits that timed out and steps the breaker skipped are told apart.
        "limited_by": dict(Counter(r["limited_by"] for r in done if r["limited_by"])),
        "p50_seconds": percentile(seconds, 0.5),
        "p95_seconds": p95,
        "errors": sorted({r["why"].strip() for r in done if r["outcome"] != "ok"}),
    }
