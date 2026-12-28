from __future__ import annotations

from turbine_integrity_copilot import evaluation
from turbine_integrity_copilot.retrieval.bm25 import Hit
from turbine_integrity_copilot.retrieval.store import Passage, load_passages


def _hit(doc_id: str, text: str = "") -> Hit:
    return Hit(Passage(doc_id, doc_id, "c", "t", "t", "t", "l", "x", text), 1.0)


def test_metrics_count_each_evidence_item_once():
    hits = [_hit("x"), _hit("a", "Alpha  beta"), _hit("a", "alpha beta")]
    result = evaluation.score(hits, [{"doc_id": "a", "quote": "alpha beta"}, {"doc_id": "b"}])
    assert result["recall@5"] == 0.5
    assert result["mrr@10"] == 0.5
    assert 0 < result["ndcg@10"] < 0.5


def test_every_labelled_quote_exists_in_the_corpus():
    passages = load_passages("documents") + load_passages("work_orders")
    queries = evaluation.load_queries("dev") + evaluation.load_queries("held_out")
    missing = [
        (query["id"], item)
        for query in queries
        for item in query["evidence"]
        if not any(evaluation.matches(Hit(p, 0), item) for p in passages)
    ]
    assert missing == []


def test_splits_do_not_share_queries():
    dev = {q["query"] for q in evaluation.load_queries("dev")}
    held_out = {q["query"] for q in evaluation.load_queries("held_out")}
    assert dev and held_out and not dev & held_out
