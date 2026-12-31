"""Run the agent scenarios against live Vertex models and write eval/agent_results.json.

    uv run python scripts/run_scenarios.py --repeats 3
    uv run python scripts/run_scenarios.py --heldout
    uv run python scripts/run_scenarios.py --latency-screen --tag latency-screen-1

Each run costs a few model calls. Approval is never given. --heldout runs the held-out set once,
needs everything committed, refuses a second run and prints scores only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402

from turbine_integrity_copilot import (  # noqa: E402
    auth,  # noqa: E402
    heldout,
    observability,
    procedures,
    scenarios,
)
from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.llm.gemini import THINKING, GeminiLLM  # noqa: E402

RESULTS = ROOT / "eval" / "agent_results.json"
HELDOUT_RESULTS = ROOT / "eval" / "heldout_results.json"
ERRORS = ("failed", "crashed")


# A throwaway signer for this run. The runner holds no approval scope, so it cannot approve.
ISSUER = auth.LocalIssuer()
AUTHORISE = auth.authoriser(ISSUER.verifier(auth.WORKFLOW_AUDIENCE))


def confirm_token() -> str:
    return ISSUER.token("scenario-runner", auth.WORKFLOW_AUDIENCE, [auth.CONFIRM_SCOPE])


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def load_heldout() -> list[dict]:
    if HELDOUT_RESULTS.exists():
        raise SystemExit(f"{HELDOUT_RESULTS.name} exists: the held-out set has already been run")
    text = heldout.HELDOUT.read_text(encoding="utf-8-sig")
    task_types = {p.task_type for p in procedures.load_procedures() if p.status == "approved"}
    items, problems = heldout.check_format(text, task_types)
    if problems:
        raise SystemExit("\n".join(problems))
    if any(s["label_status"] != "reviewed" for s in items):
        raise SystemExit("every held-out scenario must be marked reviewed")
    if git("status", "--porcelain"):
        raise SystemExit("commit everything first, so the result names what was run")
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--images-only", action="store_true", help="image scenarios; not saved")
    parser.add_argument("--heldout", action="store_true", help="one run, scores only")
    parser.add_argument(
        "--drafter-thinking",
        choices=["default", "low", "medium", "high"],
        help="experiment arm: cap the drafter's reasoning",
    )
    parser.add_argument("--tag", help="write eval/experiments/<tag>.json, not the main results")
    parser.add_argument(
        "--latency-screen",
        action="store_true",
        help="the fixed 10-request timing run: one warm-up, one at a time, once",
    )
    args = parser.parse_args()
    if args.latency_screen:
        if args.heldout or args.images_only or args.drafter_thinking:
            parser.error("--latency-screen runs the plan as written")
        if not args.tag:
            parser.error("--latency-screen needs --tag")
        if (ROOT / "eval" / "experiments" / f"{args.tag}.json").exists():
            parser.error("that tag has results already; a timing run is not overwritten")
        args.repeats, args.workers = 1, 1
    if args.heldout and (args.drafter_thinking or args.tag):
        parser.error("the held-out set is not for experiments")
    if args.drafter_thinking and not args.tag:
        parser.error("--drafter-thinking needs --tag")

    results, items = RESULTS, None
    if args.heldout:
        results, items = HELDOUT_RESULTS, load_heldout()
        args.repeats, args.images_only = 1, False

    log = "heldout.jsonl" if args.heldout else "scenarios.jsonl"
    if args.tag:
        results = ROOT / "eval" / "experiments" / f"{args.tag}.json"
        results.parent.mkdir(exist_ok=True)
        log = f"experiment-{args.tag}.jsonl"
    observability.configure(ROOT / "logs" / log)
    level = args.drafter_thinking
    thinking = {"drafter": None if level == "default" else level} if level else None
    llm = GeminiLLM(thinking=thinking)
    items = items or scenarios.load_scenarios()
    if args.images_only:
        items = [s for s in items if s.get("inspection")]
    warmup = None
    if args.latency_screen:
        by_id = {s["id"]: s for s in items}
        warmup = by_id[scenarios.SCREEN_WARMUP]
        items = [by_id[i] for i in scenarios.SCREEN_IDS]
    # Load indexes once before the threads start.
    build_graph(llm, checkpointer=InMemorySaver())

    def run(job: tuple[dict, int]) -> dict:
        scenario, repeat = job
        inspection = scenario.get("inspection")
        inspector = scenarios.ScenarioInspector(inspection) if inspection else None
        graph = build_graph(
            llm, checkpointer=InMemorySaver(), inspector=inspector, authorise=AUTHORISE
        )
        config = {"configurable": {"thread_id": f"{scenario['id']}-{repeat}"}}
        started_at = datetime.now(UTC).isoformat(timespec="seconds")
        request = {"question": scenario["question"], "asset_id": scenario["asset_id"]}
        if inspection:
            request["image_id"] = "0"
        with observability.span("request", root=True):
            result, suggested, stretches = scenarios.invoke_timed(
                graph,
                request,
                config,
                scenario.get("task_type"),
                lambda: auth.credential(confirm_token()),
            )
        diagnostics = dict(result.get("diagnostics") or {})
        rejected = diagnostics.pop("rejected", [])
        return {
            "id": scenario["id"],
            "diagnostics": diagnostics,
            "calls": [t for t in result.get("trace", []) if "model" in t],
            "_rejected": rejected,
            "_answer": result.get("answer"),
            "trace_id": result.get("trace_id"),
            "repeat": repeat,
            "status": result.get("status"),
            "reason": result.get("reason"),
            "limited": result.get("limited"),
            "hazards": result.get("hazards", []),
            "work_order_note": (result.get("answer") or {}).get("work_order_note"),
            "quotes": len((result.get("answer") or {}).get("quotes", [])),
            "summaries": len((result.get("answer") or {}).get("summary_unverified", [])),
            "withheld": ((result.get("answer") or {}).get("withheld_claims") or {}).get("count", 0),
            "checks": scenarios.check(scenario, result, suggested),
            "suggested_task_type": suggested,
            "started_at": started_at,
            "stretches": stretches,
            "seconds": round(sum(stretches), 1),
            "tokens": result.get("tokens", 0),
            "cost_usd": round(result.get("cost_usd", 0.0), 6),
            "unpriced_calls": result.get("unpriced_calls", 0),
            "models": sorted({t["model"] for t in result.get("trace", []) if "model" in t}),
        }

    def run_safely(job: tuple[dict, int]) -> dict:
        """One crash must not lose a run that can only be made once: it counts as a failure."""
        try:
            return run(job)
        except Exception as exc:  # noqa: BLE001
            return {
                "id": job[0]["id"],
                "repeat": job[1],
                "status": "crashed",
                "reason": f"runner: {type(exc).__name__}",
                "checks": {"status": False},
                "stretches": [],
                "seconds": 0.0,
                "tokens": 0,
                "cost_usd": 0.0,
                "unpriced_calls": 0,
                "models": [],
            }

    if warmup:
        run_safely((warmup, 0))  # not recorded

    jobs = [(s, r) for r in range(1, args.repeats + 1) for s in items]
    with ThreadPoolExecutor(args.workers) as pool:
        runs = list(pool.map(run_safely, jobs))

    # Model text stays out of the results file. For an experiment it is kept locally, to read.
    rejected = [
        {"id": r["id"], "repeat": r["repeat"], **item}
        for r in runs
        for item in r.pop("_rejected", [])
    ]
    answers = [
        {"id": r["id"], "repeat": r["repeat"], "answer": r.pop("_answer", None)} for r in runs
    ]
    if args.tag:
        (ROOT / "logs" / f"experiment-{args.tag}-answers.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in answers), encoding="utf-8", newline="\n"
        )
        lines = "".join(json.dumps(item) + "\n" for item in rejected)
        (ROOT / "logs" / f"experiment-{args.tag}-rejected.jsonl").write_text(
            lines, encoding="utf-8", newline="\n"
        )

    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    seconds = [r["seconds"] for r in runs]
    report = {
        "date": datetime.now(UTC).date().isoformat(),
        "code_version": commit,
        "models": sorted({m for r in runs for m in r["models"]}),
        "drafter_thinking": args.drafter_thinking or THINKING.get("drafter", "default"),
        "repeats": args.repeats,
        "scenarios": len(items),
        "summary": scenarios.summarise(runs),
        "seconds_p50": percentile(seconds, 0.5),
        "seconds_p95": percentile(seconds, 0.95),
        "mean_tokens": round(sum(r["tokens"] for r in runs) / len(runs)),
        "mean_cost_usd": round(sum(r["cost_usd"] for r in runs) / len(runs), 5),
        "unpriced_calls": sum(r["unpriced_calls"] for r in runs),
        "runs": sorted(runs, key=lambda r: (r["id"], r["repeat"])),
    }
    if args.latency_screen:
        report["latency_screen"] = scenarios.latency_screen(runs)
    if not args.images_only:
        results.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=2))
    if args.heldout:
        print("statuses", dict(Counter(r["status"] for r in runs)))
        print("errors", dict(Counter(r["reason"] for r in runs if r["status"] in ERRORS)))
        return 0
    for r in report["runs"]:
        failed = [name for name, ok in r["checks"].items() if not ok]
        if failed:
            print(r["id"], r["repeat"], r["status"], r["reason"], r["hazards"], "FAILED", failed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
