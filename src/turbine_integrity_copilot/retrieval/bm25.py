from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import bm25s
import Stemmer

from .store import Passage


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float

    @property
    def citation(self) -> str:
        return f"{self.passage.title} ({self.passage.locator}) [{self.passage.chunk_id}]"


class BM25Index:
    """In-process BM25 over titles and text, with metadata filtering."""

    def __init__(self, passages: list[Passage]) -> None:
        if not passages:
            raise ValueError("cannot index an empty collection")
        self.passages = passages
        self._stemmer = Stemmer.Stemmer("english")
        self._model = bm25s.BM25()
        self._model.index(
            self._tokenize([f"{p.title}. {p.text}" for p in passages]), show_progress=False
        )

    def _tokenize(self, texts: list[str]) -> list[list[str]]:
        return bm25s.tokenize(
            texts, stopwords="en", stemmer=self._stemmer, return_ids=False, show_progress=False
        )

    def search(
        self,
        query: str,
        top_k: int = 5,
        where: Callable[[Passage], bool] | None = None,
    ) -> list[Hit]:
        """Best matches first. Passages sharing no term with the query are never returned."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        tokens = self._tokenize([query])[0]
        if not tokens:
            return []
        scores = self._model.get_scores(tokens)
        hits = [
            Hit(passage, float(score))
            for passage, score in zip(self.passages, scores, strict=True)
            if score > 0 and (where is None or where(passage))
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.passage.chunk_id))
        return hits[:top_k]
