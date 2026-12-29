"""Reciprocal rank fusion of BM25 and dense results.

Ranks are fused, not scores, because the two scales are not comparable.
"""

from __future__ import annotations

from collections.abc import Callable

from .bm25 import Hit
from .store import Passage

# The conventional constant and a fixed candidate depth; neither was tuned on our queries.
RRF_K = 60
DEPTH = 50


def reciprocal_rank_fusion(rankings: list[list[Hit]], k: int = RRF_K) -> list[Hit]:
    scores: dict[str, float] = {}
    passages: dict[str, Passage] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            chunk_id = hit.passage.chunk_id
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (k + rank)
            passages[chunk_id] = hit.passage
    order = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [Hit(passages[chunk_id], scores[chunk_id]) for chunk_id in order]


class HybridIndex:
    def __init__(self, *indexes) -> None:
        self._indexes = indexes

    def search(
        self,
        query: str,
        top_k: int = 5,
        where: Callable[[Passage], bool] | None = None,
    ) -> list[Hit]:
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        depth = max(DEPTH, top_k)
        rankings = [index.search(query, depth, where) for index in self._indexes]
        return reciprocal_rank_fusion(rankings)[:top_k]
