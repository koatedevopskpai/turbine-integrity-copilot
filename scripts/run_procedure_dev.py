"""Run the procedure-matching questions as development checks, recording the model's choice.

    uv run python scripts/run_procedure_dev.py --tag plan-a --repeats 3

The 60 and the 20 are development questions now. This never touches the acceptance result. It
needs everything committed and refuses to overwrite a result. Targets: docs/business-case.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from run_procedure_acceptance import git, summarise, verdict  # noqa: E402

SETS = {"sixty": "procedure_acceptance.jsonl", "twenty": "procedure_spot_check.jsonl"}
NOT_A_SERVICE_ERROR = "no quoted evidence survived checking"


def meets(name: str, record: dict) -> dict[str, bool]:
    """Each target for one run of one set. Cost and time are judged on the 60 only."""
    summary = record["summary"]
    shown, declined = summary["expected_shown"][0], summary["none_correct"][0]
    checks = {
        "no_wrong": summary["wrong_shown"] == 0,
        "shown": shown >= (46 if name == "sixty" else 16),
        "declines": declined >= (11 if name == "sixty" else 3),
    }
    if name == "sixty":
        checks |= {
            "cost": record["mean_cost_usd"] <= 0.015,
            "typical_time": record["p50_seconds"] <= 10,
            "slow_time": record["p95_seconds"] <= 45,
        }
    return checks


def main() -> int:
    from langgraph.checkpoint.memory import InMemorySaver

    from turbine_integrity_copilot.agents.graph import build_graph
    from turbine_integrity_copilot.llm.gemini import GeminiLLM

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--rows", help="only these rows of the 60, comma-separated")
    args = parser.parse_args()
    results = ROOT / "eval" / "experiments" / f"{args.tag}.json"
    if results.exists():
        raise SystemExit(f"{results.name} exists")
    if git("status", "--porcelain"):
        raise SystemExit("commit everything first, so the result names what was run")

    llm = GeminiLLM()
    build_graph(llm, checkpointer=InMemorySaver())  # load indexes before the threads start

    def run(job: tuple[str, int, dict]) -> dict:
        name, repeat, item = job
        started = time.perf_counter()
        try:
            graph = build_graph(llm, checkpointer=InMemorySaver())
            result = graph.invoke(
                {"question": item["question"], "asset_id": item["asset_id"], "image_id": None},
                {"configurable": {"thread_id": f"{args.tag}-{name}-{repeat}-{item['no']}"}},
            )
        except Exception as error:  # noqa: BLE001 - a crash counts against the row
            result = {"status": "crashed", "reason": type(error).__name__}
        paused = "__interrupt__" in result
        status = "paused" if paused else result.get("status")
        reason = result.get("reason")
        errored = status == "crashed" or (status == "failed" and reason != NOT_A_SERVICE_ERROR)
        answer = result.get("answer") or {}
        shown = None
        if not paused and not errored:
            shown = (answer.get("procedure") or {}).get("task_type", "none")
        plan = result.get("plan") or {}
        return {
            "set": name,
            "repeat": repeat,
            "no": item["no"],
            "expected": item["expected"],
            "shown": shown,
            "result": verdict(item["expected"], shown),
            "chosen_task_type": plan.get("task_type"),
            "wants_work_order": plan.get("wants_work_order"),
            "procedure_found": bool(result.get("reference")),
            "status": status,
            "reason": reason,
            "seconds": round(time.perf_counter() - started, 1),
            "cost_usd": round(result.get("cost_usd", 0.0), 6),
            "models": sorted({t["model"] for t in result.get("trace", []) if "model" in t}),
        }

    items = {
        name: [json.loads(x) for x in (ROOT / "eval" / f).read_text("utf-8").splitlines()]
        for name, f in SETS.items()
    }
    if args.rows:
        wanted = {int(n) for n in args.rows.split(",")}
        items = {"sixty": [i for i in items["sixty"] if i["no"] in wanted]}
    commit = git("rev-parse", "--short", "HEAD")
    jobs = [(n, r, i) for r in range(1, args.repeats + 1) for n in items for i in items[n]]
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(run, jobs))

    runs = []
    for name in items:
        for repeat in range(1, args.repeats + 1):
            part = [r for r in rows if r["set"] == name and r["repeat"] == repeat]
            seconds = sorted(r["seconds"] for r in part)
            record = {
                "set": name,
                "repeat": repeat,
                "summary": summarise(part),
                "mean_cost_usd": round(sum(r["cost_usd"] for r in part) / len(part), 5),
                "p50_seconds": seconds[len(seconds) // 2],
                "p95_seconds": seconds[int(0.95 * len(seconds))],
            }
            record["summary"].pop("passed")  # that is the acceptance rule, not these targets
            if not args.rows:
                record["targets"] = meets(name, record)
            runs.append(record)
    report = {
        "kind": "development, not acceptance",
        "date": datetime.now(UTC).date().isoformat(),
        "commit": commit,
        "cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
        "runs": runs,
        "rows": rows,
    }
    results.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    for r in rows:
        if r["result"] != "Right":
            print(
                r["set"], r["repeat"], r["no"], "|", r["expected"], "| chose",
                r["chosen_task_type"], "| shown", r["shown"], "|", r["status"], "|", r["result"],
            )  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
