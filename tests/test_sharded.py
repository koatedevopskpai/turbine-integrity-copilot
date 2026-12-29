from __future__ import annotations

import numpy as np
import pytest

from turbine_integrity_copilot.retrieval.sharded import ShardedIndex, ShardUnavailable

rng = np.random.default_rng(0)
VECTORS = rng.normal(size=(600, 16)).astype("float32")
SITES = rng.integers(0, 5, len(VECTORS))


def _exact(ids):
    def search(query, top_k):
        scores = VECTORS[ids] @ query
        best = np.argsort(-scores)[:top_k]
        return [(float(scores[i]), int(ids[i])) for i in best]

    return search


SHARDS = {site: _exact(np.flatnonzero(SITES == site)) for site in range(5)}


@pytest.mark.parametrize("workers", [1, 4])
def test_merged_shards_match_one_exact_index(workers):
    index = ShardedIndex(SHARDS, workers=workers)
    everything = _exact(np.arange(len(VECTORS)))
    for query in rng.normal(size=(20, 16)).astype("float32"):
        assert [i for _, i in index.search(query, 10)] == [i for _, i in everything(query, 10)]


def test_a_filter_on_the_shard_key_searches_only_that_shard():
    called = []
    shards = {k: (lambda q, n, k=k: called.append(k) or [(float(k), k)]) for k in range(4)}
    assert ShardedIndex(shards).search(None, 3, keys=[2, 9]) == [(2.0, 2)]
    assert called == [2]


def test_a_failing_shard_fails_the_search():
    def broken(query, top_k):
        raise OSError("secret host")

    with pytest.raises(ShardUnavailable, match="shard b: OSError$"):
        ShardedIndex({"a": lambda q, n: [(1.0, 1)], "b": broken}).search(None, 1)
