"""Run one request through the workflow with live Vertex models.

    uv run python scripts/ask.py "How should we make a converter cabinet safe?" --asset WT-02
    uv run python scripts/ask.py "Raise a work order for the blade erosion" --asset WT-01

A work order stops for approval. Approval records a decision; nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.types import Command  # noqa: E402

from turbine_integrity_copilot.agents.graph import build_graph  # noqa: E402
from turbine_integrity_copilot.llm.gemini import GeminiLLM  # noqa: E402


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--asset", help="asset ID such as WT-01")
    args = parser.parse_args()

    graph = build_graph(GeminiLLM(), checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "cli"}}
    result = graph.invoke({"question": args.question, "asset_id": args.asset}, config)

    if "__interrupt__" in result:
        print(json.dumps(result["__interrupt__"][0].value, indent=2, ensure_ascii=False))
        name = input("Your name to approve, or leave blank to reject: ").strip()
        decision = {"approved": bool(name), "approver": name}
        result = graph.invoke(Command(resume=decision), config)

    keys = (
        "status",
        "reason",
        "notice",
        "answer",
        "safety",
        "approval",
        "llm_calls",
        "tokens",
        "trace",
    )
    print(json.dumps({k: result[k] for k in keys if k in result}, indent=2, ensure_ascii=False))
    return 0 if result.get("status") != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
