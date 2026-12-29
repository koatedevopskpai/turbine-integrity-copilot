"""Run the agent scenarios against live Vertex models and write eval/agent_results.json.

    uv run python scripts/run_scenarios.py --repeats 3

Each run costs a few model calls. Approval is never given.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from turbine_integrity_copilot import observability, scenarios  # noqa: E402
from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM  # noqa: E402

RESULTS = ROOT / "eval" / "agent_results.json"


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--images-only", action="store_true", help="image scenarios; not saved")
    args = parser.parse_args()

    observability.configure(ROOT / "logs" / "scenarios.jsonl")
    llm = GeminiLLM()
    items = scenarios.load_scenarios()
    if args.images_only:
        items = [s for s in items if s.get("inspection")]
    # Load indexes once before the threads start.
    build_graph(llm, checkpointer=InMemorySaver())

    def run(job: tuple[dict, int]) -> dict:
        scenario, repeat = job
        inspection = scenario.get("inspection")
        inspector = scenarios.ScenarioInspector(inspection) if inspection else None
        graph = build_graph(llm, checkpointer=InMemorySaver(), inspector=inspector)
        config = {"configurable": {"thread_id": f"{scenario['id']}-{repeat}"}}
        started = time.perf_counter()
        request = {"question": scenario["question"], "asset_id": scenario["asset_id"]}
        if inspection:
            request["image_id"] = "0"
        result = graph.invoke(request, config)
        # The harness confirms the task type as a person would. It never approves.
        suggested = None
        payload = result["__interrupt__"][0].value if "__interrupt__" in result else {}
        if "options" in payload:
            suggested = payload["suggested_task_type"]
            decision = {"task_type": scenario["task_type"], "confirmed_by": "scenario runner"}
            result = graph.invoke(Command(resume=decision), config)
        return {
            "id": scenario["id"],
            "trace_id": result.get("trace_id"),
            "repeat": repeat,
            "status": result.get("status"),
            "reason": result.get("reason"),
            "hazards": result.get("hazards", []),
            "work_order_note": (result.get("answer") or {}).get("work_order_note"),
            "quotes": len((result.get("answer") or {}).get("quotes", [])),
            "summaries": len((result.get("answer") or {}).get("summary_unverified", [])),
            "withheld": len((result.get("answer") or {}).get("withheld_claims", [])),
            "checks": scenarios.check(scenario, result, suggested),
            "suggested_task_type": suggested,
            "seconds": round(time.perf_counter() - started, 1),
            "tokens": result.get("tokens", 0),
            "cost_usd": round(result.get("cost_usd", 0.0), 6),
            "unpriced_calls": result.get("unpriced_calls", 0),
            "models": sorted({t["model"] for t in result.get("trace", []) if "model" in t}),
        }

    jobs = [(s, r) for r in range(1, args.repeats + 1) for s in items]
    with ThreadPoolExecutor(args.workers) as pool:
        runs = list(pool.map(run, jobs))

    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    seconds = [r["seconds"] for r in runs]
    report = {
        "date": datetime.now(UTC).date().isoformat(),
        "code_version": commit,
        "models": sorted({m for r in runs for m in r["models"]}),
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
    if not args.images_only:
        RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in report.items() if k != "runs"}, indent=2))
    for r in report["runs"]:
        failed = [name for name, ok in r["checks"].items() if not ok]
        if failed:
            print(r["id"], r["repeat"], r["status"], r["reason"], r["hazards"], "FAILED", failed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
