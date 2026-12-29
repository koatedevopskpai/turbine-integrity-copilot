from __future__ import annotations

import re
import tomllib

from turbine_integrity_copilot.config import REPO_ROOT
from turbine_integrity_copilot.retrieval.store import load_passages

SOURCES = tomllib.loads((REPO_ROOT / "corpus" / "sources.toml").read_text(encoding="utf-8"))
ALLOWED = {"OGL-UK-3.0", "CC-BY-4.0"}


def test_every_source_is_pinned_licensed_and_attributed():
    for source in SOURCES["source"]:
        assert len(source["sha256"]) == 64, source["id"]
        assert source["licence"] in ALLOWED, source["id"]
        assert source["attribution"], source["id"]


def test_corpus_holds_exactly_the_listed_sources():
    listed = {source["id"] for source in SOURCES["source"]}
    assert {p.doc_id for p in load_passages("documents")} == listed


def test_corpus_has_no_email_addresses():
    assert not [p.chunk_id for p in load_passages("documents") if re.search(r"\w@\w+\.\w", p.text)]
