"""Scatter-gather search over shards, merging by score.

Scores are comparable only when every shard uses the same embedding model and metric. A filter
on the shard key sends the query to that shard alone.
"""

from __future__ import annotations

import heapq
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor

# (query, top_k) -> [(score, id)], best first; higher scores are better.
Shard = Callable[[object, int], Sequence[tuple[float, int]]]


class ShardUnavailable(RuntimeError):
    """A shard failed, so the merged result would be silently incomplete."""


class ShardedIndex:
    def __init__(self, shards: Mapping[object, Shard], *, workers: int = 1) -> None:
        if not shards:
            raise ValueError("at least one shard is required")
        self._shards = dict(shards)
        self._pool = ThreadPoolExecutor(workers) if workers > 1 else None

    def search(
        self, query: object, top_k: int, keys: Sequence[object] | None = None
    ) -> list[tuple[float, int]]:
        """The best top_k across all shards, or across the named ones."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        chosen = list(self._shards) if keys is None else [k for k in keys if k in self._shards]

        def ask(key: object) -> Sequence[tuple[float, int]]:
            try:
                return self._shards[key](query, top_k)
            except Exception as exc:  # noqa: BLE001 - a partial answer must not pass as whole
                raise ShardUnavailable(f"shard {key}: {type(exc).__name__}") from None

        found = self._pool.map(ask, chosen) if self._pool else map(ask, chosen)
        return heapq.nsmallest(
            top_k, (hit for hits in found for hit in hits), key=lambda h: (-h[0], h[1])
        )
