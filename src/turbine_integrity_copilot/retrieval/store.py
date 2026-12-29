from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from turbine_integrity_copilot.config import REPO_ROOT

CORPUS_DIR = REPO_ROOT / "data" / "corpus"


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    doc_id: str
    collection: str
    doc_type: str
    topic: str
    title: str
    locator: str
    licence: str
    text: str
    asset_id: str | None = None
    date: str | None = None


def load_passages(collection: str, corpus_dir: Path = CORPUS_DIR) -> list[Passage]:
    """Load one collection: "documents" or "work_orders" (which includes incidents)."""
    name = {"documents": "chunks.jsonl", "work_orders": "work_orders.jsonl"}[collection]
    with (corpus_dir / name).open(encoding="utf-8") as handle:
        return [Passage(**json.loads(line)) for line in handle if line.strip()]
