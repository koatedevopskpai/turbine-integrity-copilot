from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from turbine_integrity_copilot.retrieval.bm25 import BM25Index
from turbine_integrity_copilot.retrieval.dense import DenseIndex
from turbine_integrity_copilot.retrieval.embeddings import EmbeddingCache, format_query
from turbine_integrity_copilot.retrieval.hybrid import HybridIndex, reciprocal_rank_fusion
from turbine_integrity_copilot.retrieval.store import Passage


def _passage(name: str, text: str) -> Passage:
    return Passage(name, name, "c", "t", "t", "title", "l", "x", text)


PASSAGES = [_passage("a", "gearbox oil leak"), _passage("b", "blade crack repair")]


def _fake_embed(text: str) -> list[float]:
    return [1.0 + text.count("gearbox"), 1.0 + text.count("blade")]


def _cache(tmp_path: Path, embed=_fake_embed) -> EmbeddingCache:
    return EmbeddingCache(tmp_path / "vectors.npz", embed)


def test_dense_search_ranks_by_similarity_and_filters(tmp_path: Path):
    index = DenseIndex(PASSAGES, _cache(tmp_path))
    assert [h.passage.chunk_id for h in index.search("blade")] == ["b", "a"]
    assert [h.passage.chunk_id for h in index.search("blade", where=lambda p: p.doc_id == "a")] == [
        "a"
    ]
    assert index.search("   ") == []


def test_cache_is_reused_without_an_embedder(tmp_path: Path):
    first = _cache(tmp_path)
    vectors = first.get_many(["gearbox", "blade", "gearbox"])
    first.save(["gearbox", "blade"])

    def refuse(_text: str):
        raise AssertionError("should not be called")

    second = _cache(tmp_path, refuse)
    assert np.allclose(second.get_many(["gearbox", "blade", "gearbox"]), vectors)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)


def test_zero_vector_is_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="no direction"):
        _cache(tmp_path, lambda _: [0.0, 0.0]).get_many(["x"])


def test_fusion_rewards_agreement_between_rankings(tmp_path: Path):
    a, b = (BM25Index(PASSAGES).search(q)[0] for q in ("gearbox", "blade"))
    fused = reciprocal_rank_fusion([[a, b], [b]])
    assert [h.passage.chunk_id for h in fused] == ["b", "a"]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)


def test_hybrid_returns_a_dense_only_match(tmp_path: Path):
    hybrid = HybridIndex(BM25Index(PASSAGES), DenseIndex(PASSAGES, _cache(tmp_path)))
    assert {h.passage.chunk_id for h in hybrid.search("gearbox")} == {"a", "b"}


def test_query_format_names_the_task():
    assert format_query("x") == "task: search result | query: x"
