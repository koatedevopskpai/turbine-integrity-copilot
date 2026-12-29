from __future__ import annotations

import pytest

from turbine_integrity_copilot.retrieval.bm25 import BM25Index
from turbine_integrity_copilot.retrieval.store import load_passages
from turbine_integrity_copilot.retrieval.tools import search_documents, search_work_orders


def test_hits_carry_a_citation():
    hit = search_documents("testing the air with a gas detector", retriever="bm25")[0]
    assert hit.passage.doc_id == "hse-indg258"
    assert hit.passage.chunk_id in hit.citation
    assert hit.passage.locator in hit.citation


def test_work_order_filters_are_applied():
    hits = search_work_orders(
        "blade",
        asset_id="WT-01",
        date_from="2025-01-01",
        date_to="2025-12-31",
        top_k=20,
        retriever="bm25",
    )
    assert [h.passage.chunk_id for h in hits] == ["WO-004"]


def test_query_with_no_matching_terms_returns_nothing():
    assert search_documents("zzzz qqqq", retriever="bm25") == []
    assert search_documents("the and of", retriever="bm25") == []


def test_invalid_top_k_is_rejected():
    with pytest.raises(ValueError):
        BM25Index(load_passages("work_orders")).search("blade", top_k=0)


def test_chunk_ids_are_unique():
    for collection in ("documents", "work_orders"):
        ids = [p.chunk_id for p in load_passages(collection)]
        assert len(ids) == len(set(ids))
