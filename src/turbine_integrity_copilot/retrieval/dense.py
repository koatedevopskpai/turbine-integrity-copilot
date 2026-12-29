from __future__ import annotations

from collections.abc import Callable

from .bm25 import Hit
from .embeddings import EmbeddingCache, format_document, format_query
from .store import Passage


class DenseIndex:
    """Exact cosine search. The corpus is small enough that no approximate index is needed."""

    def __init__(self, passages: list[Passage], cache: EmbeddingCache) -> None:
        if not passages:
            raise ValueError("cannot index an empty collection")
        self.passages = passages
        self._cache = cache
        self._matrix = cache.get_many([format_document(p.title, p.text) for p in passages])

    def search(
        self,
        query: str,
        top_k: int = 5,
        where: Callable[[Passage], bool] | None = None,
    ) -> list[Hit]:
        """Nearest passages first. Unlike BM25, this returns something for any query."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        if not query.strip():
            return []
        scores = self._matrix @ self._cache.get_many([format_query(query)])[0]
        hits = [
            Hit(passage, float(score))
            for passage, score in zip(self.passages, scores, strict=True)
            if where is None or where(passage)
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.passage.chunk_id))
        return hits[:top_k]
