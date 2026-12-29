"""The read-only search tools that agents and the MCP server will call."""

from __future__ import annotations

from functools import cache

from .bm25 import BM25Index, Hit
from .dense import DenseIndex
from .embeddings import EmbeddingCache
from .hybrid import HybridIndex
from .store import load_passages

RETRIEVERS = ("bm25", "dense", "hybrid")
# Hybrid is the default (ADR-009). A query not already cached is embedded with a Vertex call.


@cache
def _embeddings() -> EmbeddingCache:
    return EmbeddingCache()


@cache
def _index(collection: str, retriever: str) -> BM25Index | DenseIndex | HybridIndex:
    if retriever == "bm25":
        return BM25Index(load_passages(collection))
    if retriever == "dense":
        return DenseIndex(load_passages(collection), _embeddings())
    if retriever == "hybrid":
        return HybridIndex(_index(collection, "bm25"), _index(collection, "dense"))
    raise ValueError(f"unknown retriever: {retriever!r}")


def search_documents(
    query: str,
    *,
    topic: str | None = None,
    doc_type: str | None = None,
    top_k: int = 5,
    retriever: str = "hybrid",
) -> list[Hit]:
    """Search safety guidance and research papers."""
    return _index("documents", retriever).search(
        query,
        top_k,
        lambda p: (
            (topic is None or p.topic == topic) and (doc_type is None or p.doc_type == doc_type)
        ),
    )


def search_work_orders(
    query: str,
    *,
    asset_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    top_k: int = 5,
    retriever: str = "hybrid",
) -> list[Hit]:
    """Search synthetic work orders and incidents. Dates are ISO, inclusive."""
    return _index("work_orders", retriever).search(
        query,
        top_k,
        lambda p: (
            (asset_id is None or p.asset_id == asset_id)
            and (date_from is None or p.date >= date_from)
            and (date_to is None or p.date <= date_to)
        ),
    )
