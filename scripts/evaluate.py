"""Score retrieval on the labelled queries.

uv run python scripts/evaluate.py                   # dev metrics, BM25
uv run python scripts/evaluate.py --retriever hybrid
uv run python scripts/evaluate.py --check           # fail on regression (used in CI)
uv run python scripts/evaluate.py --write-baseline  # record a new dev baseline
uv run python scripts/evaluate.py --split held_out  # final reporting only; never tune on it
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot import evaluation  # noqa: E402
from turbine_integrity_copilot.retrieval import tools  # noqa: E402

EMBEDDINGS = "data/embeddings/gemini-embedding-2-768.npz"
TOLERANCE = 0.02
INPUTS = ("eval/queries.jsonl", "data/corpus/chunks.jsonl", "data/corpus/work_orders.jsonl")


def digest(relative: str) -> str:
    data = (ROOT / relative).read_bytes()
    if not relative.endswith(".npz"):
        # Normalise line endings so the hash is the same on Windows and Linux.
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def search(query: dict, retriever: str):
    tool = (
        tools.search_documents if query["collection"] == "documents" else tools.search_work_orders
    )
    return tool(query["query"], top_k=10, retriever=retriever, **query["filters"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "held_out"), default="dev")
    parser.add_argument("--retriever", choices=tools.RETRIEVERS, default="bm25")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()
    if args.split != "dev" and (args.check or args.write_baseline):
        parser.error("the baseline and regression gate use the dev split only")

    baseline_path = ROOT / "eval" / f"baseline_{args.retriever}.json"
    inputs = INPUTS if args.retriever == "bm25" else (*INPUTS, EMBEDDINGS)
    result = evaluation.evaluate(
        evaluation.load_queries(args.split), lambda q: search(q, args.retriever)
    )
    report = {
        "retriever": args.retriever,
        "split": args.split,
        "inputs": {p: digest(p) for p in inputs},
    }
    report |= {k: v for k, v in result.items() if k != "per_query"}
    print(json.dumps(report, indent=2))
    missed = [r["id"] for r in result["per_query"] if r["recall@5"] < 1]
    print(f"queries with evidence missing from the top 5: {', '.join(missed) or 'none'}")

    if args.write_baseline:
        baseline_path.write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    if args.check:
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        if baseline["inputs"] != report["inputs"]:
            print("FAIL: corpus or queries changed; review and record a new baseline")
            return 1
        failed = [
            f"{m}: {report['overall'][m]} < {baseline['overall'][m]} - {TOLERANCE}"
            for m in evaluation.METRICS
            if report["overall"][m] < baseline["overall"][m] - TOLERANCE
        ]
        if failed:
            print("FAIL: " + "; ".join(failed))
            return 1
        print("PASS: no regression against the baseline")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
