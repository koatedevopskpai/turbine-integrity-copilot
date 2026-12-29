# Vector search benchmark

FAISS indexes and sharded scatter-gather search over **synthetic** 768-dimension vectors, on a 6-core laptop with 15.3 GB of RAM, one thread per query, 200 queries, top 10. Run on 2026-12-29.

```
uv run --extra bench python scripts/benchmark_vectors.py --size 1000000
```

## 1,000,000 vectors

| Index | Setting | Recall@10 | p95 ms | Recall@10, one site | p95 ms, one site | Index MB | Also needs MB | Build s |
|---|---|---|---|---|---|---|---|---|
| Exact |  | 1.000 | 97.97 | 1.000 | 26.91 | 2,930 | 0 | 4 |
| HNSW | ef 64 | 1.000 | 0.37 | 0.932 | 0.51 | 3,189 | 0 | 189 |
| HNSW | ef 256 | 1.000 | 0.85 | 1.000 | 1.07 | 3,189 | 0 | 189 |
| HNSW, 8-bit | ef 64 | 0.975 | 0.96 | 0.930 | 1.09 | 992 | 0 | 424 |
| HNSW, 8-bit | ef 256 | 0.975 | 1.98 | 0.990 | 1.88 | 992 | 0 | 424 |
| IVF-PQ + re-rank | nprobe 16 | 0.986 | 1.08 | 1.000 | 0.77 | 112 | 2,930 | 81 |
| IVF-PQ + re-rank | nprobe 64 | 0.986 | 1.96 | 1.000 | 0.99 | 112 | 2,930 | 81 |
| IVF-PQ, 20 shards | nprobe 16 | 1.000 | 13.97 | 1.000 | 0.6 | 355 | 2,930 | 105 |
| IVF-PQ, 20 shards | nprobe 64 | 1.000 | 13.47 | 1.000 | 0.63 | 355 | 2,930 | 105 |

## 100,000 vectors

| Index | Setting | Recall@10 | p95 ms | Recall@10, one site | p95 ms, one site | Index MB | Also needs MB | Build s |
|---|---|---|---|---|---|---|---|---|
| Exact |  | 1.000 | 9.82 | 1.000 | 2.49 | 293 | 0 | 0 |
| HNSW | ef 64 | 1.000 | 0.27 | 0.930 | 0.24 | 319 | 0 | 11 |
| HNSW | ef 256 | 1.000 | 0.63 | 1.000 | 0.55 | 319 | 0 | 11 |
| HNSW, 8-bit | ef 64 | 0.980 | 0.84 | 0.925 | 0.84 | 99 | 0 | 32 |
| HNSW, 8-bit | ef 256 | 0.980 | 1.49 | 0.992 | 1.3 | 99 | 0 | 32 |
| IVF-PQ + re-rank | nprobe 16 | 0.994 | 0.66 | 1.000 | 0.42 | 14 | 293 | 16 |
| IVF-PQ + re-rank | nprobe 64 | 0.994 | 0.83 | 1.000 | 0.35 | 14 | 293 | 16 |
| IVF-PQ, 20 shards | nprobe 16 | 1.000 | 8.67 | 1.000 | 0.53 | 85 | 293 | 19 |
| IVF-PQ, 20 shards | nprobe 64 | 1.000 | 8.68 | 1.000 | 0.49 | 85 | 293 | 19 |

"One site" filters to one of 20 sites, about 5% of vectors. "Also needs" is the full vectors IVF-PQ reads to re-rank, which must be stored as well as the index. Raw figures, including p50 and process memory, are in `eval/vector_benchmark_*.json`.

## What it shows

- Exact search grew from 10 ms to 98 ms at p95 with ten times the vectors. HNSW stayed under 1.1 ms, for an index of about 3.2 GB and three minutes to build.
- 8-bit HNSW is a third of the size, loses about 2.5 points of recall and took longest to build.
- IVF-PQ has the smallest index (112 MB), but re-ranking needs the 2.9 GB of full vectors.
- Filtering HNSW loses recall at the lower setting (0.93) and recovers it at the higher one.
- Sharding by site makes a one-site query cheap (0.6 ms) and an all-site query slower (14 ms), because the 20 shards are searched one after another. Each shard carries its own copy of the coarse centroids, so the total is 355 MB, not 112 MB.

## Limits

- **The data is synthetic.** Vectors are clusters built from a few hundred real embeddings, and queries come from the same generator. Real data may give lower recall, so these figures compare settings and do not predict production.
- FAISS only. pgvector and Qdrant have not been run.
- One run on a laptop, so timings are indicative. No concurrent load, updates or deletes.
- The shards are in one process. Network cost, replication and partial failure are not measured; a failed shard fails the whole search.
- 1,000,000 vectors is about 3 GB of floats. It is not a multi-terabyte test.
- The product's search does not use these indexes; its corpus is a few hundred passages.
