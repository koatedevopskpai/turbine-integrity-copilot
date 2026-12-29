"""Retrieval metrics over a labelled query set.

Relevance is labelled on evidence (a document plus a quoted phrase), not on chunk
IDs, so the labels survive changes to chunking. An evidence item may list `also`
alternatives: other passages that answer the same point, any one of which counts.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path

from .config import REPO_ROOT
from .retrieval.bm25 import Hit

QUERIES = REPO_ROOT / "eval" / "queries.jsonl"
METRICS = ("recall@5", "recall@10", "mrr@10", "ndcg@10")


def load_queries(split: str, path: Path = QUERIES) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    return [row for row in rows if row["split"] == split]


STRAIGHT_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})


def normalise(text: str) -> str:
    """Ignore case, spacing and curly versus straight quotation marks."""
    return " ".join(text.translate(STRAIGHT_QUOTES).lower().split())


def matches(hit: Hit, evidence: dict) -> bool:
    text = normalise(hit.passage.text)
    return any(
        hit.passage.doc_id == option["doc_id"] and normalise(option.get("quote", "")) in text
        for option in [evidence, *evidence.get("also", [])]
    )


def score(hits: list[Hit], evidence: list[dict]) -> dict[str, float]:
    """Each evidence item counts once, at the first rank that satisfies it."""
    if not evidence:
        raise ValueError("cannot score a query without evidence")
    found: dict[int, int] = {}
    for rank, hit in enumerate(hits[:10], start=1):
        for index, item in enumerate(evidence):
            if index not in found and matches(hit, item):
                found[index] = rank
                break
    ranks = sorted(found.values())
    ideal = sum(1 / math.log2(r + 1) for r in range(1, min(len(evidence), 10) + 1))
    return {
        "recall@5": sum(r <= 5 for r in ranks) / len(evidence),
        "recall@10": len(ranks) / len(evidence),
        "mrr@10": 1 / ranks[0] if ranks else 0.0,
        "ndcg@10": sum(1 / math.log2(r + 1) for r in ranks) / ideal,
    }


def evaluate(queries: list[dict], search: Callable[[dict], list[Hit]]) -> dict:
    """Mean metrics over answerable queries, overall and per collection."""
    per_query = [
        {
            "id": q["id"],
            "collection": q["collection"],
            "group": f"{q['collection']}/{q['style']}",
            **score(search(q), q["evidence"]),
        }
        for q in queries
        if q["answerable"]
    ]

    def mean(rows: list[dict]) -> dict:
        return {"n": len(rows)} | {
            m: round(sum(r[m] for r in rows) / len(rows), 4) for m in METRICS
        }

    return {
        "overall": mean(per_query),
        "by_collection": {
            name: mean([r for r in per_query if r["collection"] == name])
            for name in sorted({r["collection"] for r in per_query})
        },
        "by_group": {
            name: mean([r for r in per_query if r["group"] == name])
            for name in sorted({r["group"] for r in per_query})
        },
        "unanswerable_not_scored": sum(not q["answerable"] for q in queries),
        "per_query": per_query,
    }
