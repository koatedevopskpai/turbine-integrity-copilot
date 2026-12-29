from __future__ import annotations

import pytest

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
        (query["id"], option)
        for query in queries
        for item in query["evidence"]
        for option in [item, *item.get("also", [])]
        if not any(evaluation.matches(Hit(p, 0), {**option, "also": []}) for p in passages)
    ]
    assert missing == []


def test_splits_do_not_share_queries():
    dev = {q["query"] for q in evaluation.load_queries("dev")}
    held_out = {q["query"] for q in evaluation.load_queries("held_out")}
    assert dev and held_out and not dev & held_out


def test_scoring_without_evidence_is_rejected():
    with pytest.raises(ValueError, match="without evidence"):
        evaluation.score([], [])


def test_query_file_is_well_formed():
    queries = evaluation.load_queries("dev") + evaluation.load_queries("held_out")
    with evaluation.QUERIES.open(encoding="utf-8") as handle:
        assert sum(bool(line.strip()) for line in handle) == len(queries), "unknown split"
    assert len({q["id"] for q in queries}) == len(queries)
    allowed_filters = {
        "documents": {"topic", "doc_type"},
        "work_orders": {"asset_id", "date_from", "date_to"},
    }
    doc_ids = {name: {p.doc_id for p in load_passages(name)} for name in allowed_filters}
    for q in queries:
        assert q["query"].strip() and q["label_status"], q["id"]
        assert q["style"] in {"paraphrase", "identifier"}, q["id"]
        assert set(q["filters"]) <= allowed_filters[q["collection"]], q["id"]
        assert q["answerable"] == bool(q["evidence"]), q["id"]
        options = [o for item in q["evidence"] for o in [item, *item.get("also", [])]]
        for item in options:
            assert item["doc_id"] in doc_ids[q["collection"]], q["id"]
            assert item.get("quote", "").strip(), q["id"]


def test_curly_and_straight_quotes_match():
    hit = _hit("a", "Never try to \u2018sweeten\u2019 the \u201cair\u201d")
    assert evaluation.matches(hit, {"doc_id": "a", "quote": "try to 'sweeten' the \"air\""})


def test_any_alternative_satisfies_an_evidence_item_once():
    item = {"doc_id": "a", "quote": "alpha", "also": [{"doc_id": "b", "quote": "beta"}]}
    result = evaluation.score([_hit("b", "beta"), _hit("a", "alpha")], [item])
    assert (result["recall@5"], result["mrr@10"], result["ndcg@10"]) == (1.0, 1.0, 1.0)
