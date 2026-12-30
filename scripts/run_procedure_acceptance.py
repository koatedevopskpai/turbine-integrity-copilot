"""Run the procedure-matching acceptance set once against live Vertex models.

    uv run python scripts/run_procedure_acceptance.py

The scoring rules are in docs/success-criteria.md. It needs everything committed and refuses a
second run.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

QUESTIONS = ROOT / "eval" / "procedure_acceptance.jsonl"
RESULTS = ROOT / "eval" / "experiments" / "procedure-acceptance.json"
ANSWERS = ROOT / "logs" / "procedure-acceptance-answers.jsonl"
NOT_A_SERVICE_ERROR = "no quoted evidence survived checking"


def verdict(expected: str, shown: str | None) -> str:
    """`shown` is a task type, "none", or None where the run gave no result."""
    if shown is None:
        return "No result"
    if shown == expected:
        return "Right"
    if expected == "none":
        return "Shown, none expected"
    return "Missed" if shown == "none" else "Wrong procedure"


def summarise(rows: list[dict]) -> dict:
    with_one = [r for r in rows if r["expected"] != "none"]
    without = [r for r in rows if r["expected"] == "none"]
    shown = sum(r["result"] == "Right" for r in with_one)
    declined = sum(r["result"] == "Right" for r in without)
    wrong = sum(r["result"] == "Wrong procedure" for r in rows)
    return {
        "rows": len(rows),
        "wrong_shown": wrong,
        "expected_shown": [shown, len(with_one)],
        "none_correct": [declined, len(without)],
        "no_result": sum(r["result"] == "No result" for r in rows),
        "results": dict(Counter(r["result"] for r in rows)),
        "passed": wrong == 0
        and shown * 10 >= len(with_one) * 9
        and declined * 10 >= len(without) * 9,
    }


def git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def main() -> int:
    from langgraph.checkpoint.memory import InMemorySaver

    from turbine_integrity_copilot.agents.graph import build_graph
    from turbine_integrity_copilot.llm.gemini import GeminiLLM

    if RESULTS.exists():
        raise SystemExit(f"{RESULTS.name} exists: the set has already been run")
    if git("status", "--porcelain"):
        raise SystemExit("commit everything first, so the result names what was run")
    items = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines()]
    commit = git("rev-parse", "--short", "HEAD")
    llm = GeminiLLM()
    build_graph(llm, checkpointer=InMemorySaver())  # load indexes before the threads start

    def run(item: dict) -> dict:
        started = time.perf_counter()
        row = {"no": item["no"], "expected": item["expected"]}
        try:
            graph = build_graph(llm, checkpointer=InMemorySaver())
            result = graph.invoke(
                {"question": item["question"], "asset_id": item["asset_id"], "image_id": None},
                {"configurable": {"thread_id": f"acceptance-{item['no']}"}},
            )
        except Exception as error:  # noqa: BLE001 - a crash counts against the row
            result = {"status": "crashed", "reason": type(error).__name__}
        paused = "__interrupt__" in result
        answer = result.get("answer") or {}
        status = "paused" if paused else result.get("status")
        reason = result.get("reason")
        errored = status == "crashed" or (status == "failed" and reason != NOT_A_SERVICE_ERROR)
        shown = None
        if not paused and not errored:
            shown = (answer.get("procedure") or {}).get("task_type", "none")
        row |= {
            "shown": shown,
            "result": verdict(item["expected"], shown),
            "status": status,
            "reason": reason,
            "seconds": round(time.perf_counter() - started, 1),
            "cost_usd": round(result.get("cost_usd", 0.0), 6),
            "models": sorted({t["model"] for t in result.get("trace", []) if "model" in t}),
            "_answer": answer,
        }
        return row

    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(run, items))

    # Model text stays out of the results file.
    ANSWERS.parent.mkdir(exist_ok=True)
    ANSWERS.write_text(
        "".join(json.dumps({"no": r["no"], "answer": r.pop("_answer")}) + "\n" for r in rows),
        encoding="utf-8",
    )
    seconds = sorted(r["seconds"] for r in rows)
    record = {
        "date": datetime.now(UTC).date().isoformat(),
        "commit": commit,
        "summary": summarise(rows),
        "cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
        "p50_seconds": seconds[len(seconds) // 2],
        "p95_seconds": seconds[int(0.95 * len(seconds))],
        "rows": rows,
    }
    RESULTS.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in record.items() if k != "rows"}, indent=2))
    for r in rows:
        if r["result"] != "Right":
            print(r["no"], "|", r["expected"], "|", r["shown"], "|", r["status"], "|", r["result"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
