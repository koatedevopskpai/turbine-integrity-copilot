"""Embed the corpus and the dev queries into the committed cache.

uv run python scripts/build_embeddings.py             # calls Vertex for uncached text only
uv run python scripts/build_embeddings.py --held-out  # also held-out queries, for final reporting
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot import evaluation  # noqa: E402
from turbine_integrity_copilot.config import load_model_config  # noqa: E402
from turbine_integrity_copilot.retrieval import embeddings  # noqa: E402
from turbine_integrity_copilot.retrieval.store import load_passages  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--held-out", action="store_true")
    args = parser.parse_args()

    load_model_config()  # loads .env
    splits = ["dev", "held_out"] if args.held_out else ["dev"]
    texts = [
        embeddings.format_document(p.title, p.text)
        for collection in ("documents", "work_orders")
        for p in load_passages(collection)
    ] + [embeddings.format_query(q["query"]) for s in splits for q in evaluation.load_queries(s)]

    cache = embeddings.EmbeddingCache()
    before = len(cache)
    cache.get_many(texts)
    added = len(cache) - before
    cache.save(texts)

    note = {
        "model": embeddings.TARGET,
        "dimensions": 768,
        "updated": datetime.now(UTC).date().isoformat(),
        "inputs": len(set(texts)),
        "query_splits": splits,
    }
    embeddings.CACHE_PATH.with_suffix(".json").write_text(
        json.dumps(note, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"{note['inputs']} inputs cached, {added} newly embedded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
