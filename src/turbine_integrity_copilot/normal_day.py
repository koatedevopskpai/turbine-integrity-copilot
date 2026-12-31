"""The normal-day gate: is the model service behaving well enough to measure full answers?

10 drafter and 10 verifier calls with fixed prompts, one attempt each. The definition is in
docs/success-criteria.md: per role no error of any kind, and a median under 30 s.
"""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from . import scenarios
from .agents.graph import build_graph
from .agents.schemas import Draft, Plan, SearchQueries, Statement, Verdicts
from .config import REPO_ROOT
from .cost import cost_usd
from .llm import retry
from .llm.base import LLM, Reply
from .retrieval import tools

PROMPTS_PATH = REPO_ROOT / "eval" / "normal_day_prompts.json"
RESULTS_DIR = REPO_ROOT / "eval" / "normal_day"
ROLES = ("drafter", "verifier")
SCHEMAS = {"drafter": Draft, "verifier": Verdicts}
CALLS_PER_ROLE = 10
MEDIAN_LIMIT_SECONDS = 30.0
CALL_LIMIT_SECONDS = 60.0  # the whole time budget of a request


class AlreadyRun(RuntimeError):
    """There is one attempt a day, and today's has started."""


class _Recorder:
    """A scripted model that keeps what the workflow would have sent the drafter and verifier."""

    def __init__(self, question: str) -> None:
        self.question, self.found, self.sent = question, [], {}

    def search(self, query: str, **filters):
        hits = tools.search_documents(query, **filters | {"retriever": "bm25"})
        self.found = self.found or [h.passage.chunk_id for h in hits[:2]]
        return hits

    def work_orders(self, query: str, **filters):
        return tools.search_work_orders(query, **filters | {"retriever": "bm25"})

    def generate(self, role, system, prompt, schema):
        if role in ROLES:
            self.sent[role] = {"system": system, "prompt": prompt}
        claims = [
            Statement(text="The guidance describes how this work is approached.", citations=[i])
            for i in self.found
        ]
        values = {
            Plan: Plan(in_scope=True, needs_work_history=False, wants_work_order=False),
            SearchQueries: SearchQueries(queries=[self.question]),
            Draft: Draft(answerable=True, quotes=[], summary=claims),
            Verdicts: Verdicts(),
        }
        return Reply(value=values[schema], model="recorder", input_tokens=0, output_tokens=0)


def build_prompts(count: int = CALLS_PER_ROLE) -> list[dict]:
    """The workflow's own prompts for the first development questions, with keyword search."""
    questions = [
        s
        for s in scenarios.load_scenarios()
        if not s["expects_work_order"]
        and not s.get("inspection")
        and s["expected_status"] == ["answered"]
    ]
    built = []
    for scenario in questions[:count]:
        recorder = _Recorder(scenario["question"])
        graph = build_graph(
            recorder,
            checkpointer=InMemorySaver(),
            search_documents=recorder.search,
            search_work_orders=recorder.work_orders,
        )
        graph.invoke(
            {"question": scenario["question"], "asset_id": scenario["asset_id"]},
            {"configurable": {"thread_id": scenario["id"]}},
        )
        built.append({"id": scenario["id"], **{role: recorder.sent[role] for role in ROLES}})
    return built


class NotPassed(RuntimeError):
    """The normal-day gate has not passed for the day."""


def require_passed(day: str, directory: Path | None = None) -> None:
    path = (directory or RESULTS_DIR) / f"{day}.json"
    if not path.is_file():
        raise NotPassed(f"run the normal-day check first: there is no record for {day} (UTC)")
    if json.loads(path.read_text(encoding="utf-8")).get("passed") is not True:
        raise NotPassed(f"the normal-day check did not pass on {day}")


def judge(calls: list[dict]) -> dict:
    """Pass only if every call of both roles was made, none failed and each median is in time."""
    roles = {}
    for role in ROLES:
        made = [c for c in calls if c["role"] == role]
        seconds = [c["seconds"] for c in made if c["status"] == "ok"]
        errors = [c["status"] for c in made if c["status"] != "ok"]
        median = round(statistics.median(seconds), 1) if seconds else None
        roles[role] = {
            "made": len(made),
            "errors": errors,
            "median_seconds": median,
            "passed": len(made) == CALLS_PER_ROLE
            and not errors
            and median is not None
            and median < MEDIAN_LIMIT_SECONDS,
        }
    return {"roles": roles, "passed": all(r["passed"] for r in roles.values())}


def run(
    llm: LLM,
    prompts: list[dict],
    path: Path,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> dict:
    """Make the calls one at a time. The file is created first and kept up to date."""
    if len(prompts) != CALLS_PER_ROLE:
        raise ValueError(f"the gate needs {CALLS_PER_ROLE} prompts for each role")
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"started": datetime.now(UTC).isoformat(timespec="seconds"), "calls": []}
    try:
        with path.open("x", encoding="utf-8") as file:
            json.dump(record, file)
    except FileExistsError:
        raise AlreadyRun(f"{path.name}: today's attempt has already started") from None

    def save() -> None:
        record.update(judge(record["calls"]))
        path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")

    for item in prompts:
        for role in ROLES:
            started = clock()
            call = {"id": item["id"], "role": role, "status": "ok", "cost_usd": None}
            try:
                reply = retry.within(
                    lambda role=role, sent=item[role]: llm.generate(
                        role, sent["system"], sent["prompt"], SCHEMAS[role]
                    ),
                    CALL_LIMIT_SECONDS,
                )
                call["model"] = reply.model
                call["reasoning_tokens"] = reply.reasoning_tokens
                call["cost_usd"] = cost_usd(reply.model, reply.input_tokens, reply.output_tokens)
            except Exception as exc:  # noqa: BLE001 - every failure is recorded
                status = retry.status_of(exc)
                call["status"] = type(exc).__name__ if status == "error" else status
            call["seconds"] = round(clock() - started, 1)
            record["calls"].append(call)
            save()
    return record
