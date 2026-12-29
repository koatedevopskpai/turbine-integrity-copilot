# Retrieval over multi-terabyte data: design

**Status: designed, not built or tested at this scale.** What has been run is in [scale-benchmark.md](scale-benchmark.md): FAISS on up to 1,000,000 synthetic vectors on one laptop. Figures below that go further are arithmetic or extrapolation, and are marked as such.

## What "multi-terabyte" means here

The terabytes are mostly raw images and sensor history. The search indexes are far smaller, and only some data should be embedded at all.

| Data | Held in | Searched by |
|---|---|---|
| Blade images, video | Object storage | Image and caption vectors, then metadata |
| Sensor history | Object storage as Parquet, partitioned by site, asset and month | Time and signal queries and computed features, **not** vectors |
| Manuals, procedures, work orders | Object storage, text and metadata in a database | Keywords and vectors |
| Metadata, permissions, versions | Relational database | Filters |

## Sizing

For 768-dimension vectors. The per-vector index sizes are those measured at 1,000,000 and scaled linearly, which is an assumption.

| Vectors | Raw floats | HNSW index | 8-bit HNSW index | IVF-PQ index, floats kept on disk |
|---|---|---|---|---|
| 1 million (measured) | 2.9 GB | 3.1 GB | 1.0 GB | 0.11 GB |
| 10 million | 29 GB | 31 GB | 10 GB | 1.1 GB |
| 100 million | 286 GB | 311 GB | 97 GB | 11 GB |

At 100 million, full HNSW needs several memory-heavy nodes before replication. 8-bit HNSW or IVF-PQ with re-ranking from SSD is the realistic choice. Building HNSW took 189 s per million on 6 cores, so 100 million is **at least** 5 hours on similar hardware.

## Shape

```mermaid
flowchart LR
  S[Sources] --> O[(Object storage)]
  O --> Q[Queue] --> W[Ingestion workers]
  W --> M[(Metadata and permissions)]
  W --> V[(Vector shards)]
  W --> K[(Keyword index)]
  W -. failures .-> D[Dead-letter queue]
  A[Query] --> R[Router: permissions and filters]
  R --> V
  R --> K
  V --> F[Fuse and re-rank]
  K --> F
  M --> R
```

## Sharding and filtering

- **Shard by tenant, then by a hash of the asset.** Sites differ greatly in size, so a shard per site would leave some overloaded. The benchmark sharded by site only to measure the effect of a filter.
- **Filter inside each shard** on site, asset, type, date and document version. Filtering after the search can return too few results.
- **Apply permissions in the router and again in the shard**, so a missing filter does not expose another tenant's data.
- **Route to as few shards as possible.** Measured with shards searched in turn: 0.6 ms for a one-shard query and 14 ms across 20. Real fan-out would be parallel and add network time, which is unmeasured.

## Merging results

- Vector scores merge by value only when every shard uses the same embedding model, dimension and metric. This is what `retrieval/sharded.py` does.
- Keyword (BM25) scores from different shards are **not** comparable unless term statistics are shared. Use shared statistics, or fuse by rank.
- Keyword and vector results are fused by rank, as the product does now.

## Ingestion

1. A new or changed object puts a message on a queue.
2. A worker takes a content hash. The same hash and model version means nothing to do.
3. It extracts, chunks and embeds in batches, then writes with an ID built from source, chunk and model version, so a retry overwrites rather than duplicates.
4. Repeated failures go to a dead-letter queue with the reason.
5. Deletion removes the object, its vectors and its keyword entries, and is recorded.

The queue's depth is the back-pressure signal: workers scale on it, and embedding quota caps them.

## Changing the embedding model

Vectors from two models cannot be mixed. Build a second index beside the live one, backfill it from the stored originals, compare both on a fixed evaluation set, switch the router, and keep the old index until the new one is trusted. This doubles index storage for the duration.

## Failure

- Each shard has at least two replicas; the router retries the other one.
- If a shard is still unavailable, the built code fails the whole search. A production system might instead answer with a clear "results are incomplete" notice. For safety questions I would keep failing.
- Cache query embeddings and frequent results, keyed by tenant, permissions and index version.

## What to measure

Recall against exact search on real data, p50 and p95 under concurrent load, filtered recall, ingestion rate, index build and restore time, and cost per million vectors and per thousand queries.

## Not decided

- **Engine.** pgvector, Qdrant and a managed service such as Vertex AI Vector Search are candidates. None has been run here.
- **Cost.** Not estimated: it depends on the engine, replicas and query volume.
- **Images.** The product has no image vectors yet, and their size and recall are unmeasured.
- **Offline or edge sites.** A local subset of the index is possible but not designed.

## Order of work

1. Real embeddings at a few million, to check the synthetic recall figures.
2. pgvector and Qdrant against the same ground truth, then 10 million vectors.
3. Parallel fan-out across processes, with concurrent load and a replica failure.
4. The ingestion pipeline, with duplicate, retry and deletion tests.
