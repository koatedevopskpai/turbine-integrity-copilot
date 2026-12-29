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

For 768-dimension vectors. GB means 1024³ bytes. The per-vector index sizes are those measured at 1,000,000 and scaled linearly, which is an assumption.

| Vectors | Raw floats | HNSW index | 8-bit HNSW index | IVF-PQ index, floats kept on disk |
|---|---|---|---|---|
| 1 million (measured) | 2.9 GB | 3.1 GB | 1.0 GB | 0.11 GB |
| 10 million | 29 GB | 31 GB | 10 GB | 1.1 GB |
| 100 million | 286 GB | 311 GB | 97 GB | 11 GB |

At 100 million, full HNSW needs several memory-heavy nodes before replication. 8-bit HNSW or IVF-PQ with re-ranking from SSD is the realistic choice. 8-bit HNSW took 424 s per million to build on 6 cores (full HNSW 189 s, IVF-PQ 81 s), so 100 million of the 8-bit index is **at least** 12 hours on similar hardware. A distributed build would differ and has not been measured.

**The IVF-PQ latency above is not a disk measurement.** At 1,000,000 the 2.9 GB of full vectors were very likely served from the operating system's cache. At 100 million, 286 GB will not fit, and re-ranking means random reads from SSD: its latency and IOPS are unmeasured.

The point that indexes are far smaller than the raw data holds at this size. At 1 billion vectors, full HNSW would be about 3 TB.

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
- **Cap the shard size**, for example at a few million vectors, set by what one node can rebuild in a maintenance window. A large tenant spans several shards, and one asset too large for a shard is split by date.
- **Rebalance by moving whole shards**, using more logical shards than nodes. Splitting a shard means building two new ones beside it and switching the router.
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

Writing to object storage, the metadata database, vectors and keywords is not one transaction, so:

- **The database is the source of truth.** A change is recorded there with an outbox entry, in one transaction, and workers apply it to the indexes.
- **A version goes live in one step.** Its chunks stay hidden until every index has them; then the current-version flag flips. A partial failure leaves the old version visible.
- **Deletion writes a tombstone first.** Search excludes it at once, and a late worker checks it, so an in-flight ingest cannot bring the document back.

## Changing the embedding model

Vectors from two models cannot be mixed. Build a second index beside the live one and write new changes to both while it is backfilled from the stored originals. Compare both on a fixed evaluation set, switch the router in one step, and keep the old index, still updated, until the new one is trusted, so that rolling back is another switch. This doubles index storage and write cost for the duration.

## Failure

- Each shard has at least two replicas; the router retries the other one.
- If a shard is still unavailable, the built code fails the whole search. A production system might instead answer with a clear "results are incomplete" notice. For safety questions I would keep failing.
- Cache query embeddings and frequent results, keyed by tenant, permissions and index version.
- Back up the database and originals; indexes can be rebuilt from them, but at this size a rebuild takes hours, so snapshot them too. Recovery time and data-loss targets are to be agreed with the client and tested by restoring.
- Permissions are mastered in the client's identity system and the metadata database. Shards hold a copy, and a revoked permission must reach them before it counts as revoked.

## What to measure

Recall against exact search on real data, p50 and p95 under concurrent load, filtered recall, ingestion rate, index build and restore time, and cost per million vectors and per thousand queries.

## Engine: a provisional view

| If | I would try first |
|---|---|
| The product stays in Postgres with up to about 10 million vectors | pgvector |
| Filtered, multi-tenant search at around 100 million | Qdrant, self-hosted (my working hypothesis) |
| A managed Google Cloud service is wanted | Vertex AI Vector Search |

None has been run here, and the 10 million figure is a rule of thumb, not a measurement. No choice is firm until they are compared on the same ground truth.

## Cost drivers

Not estimated. What it depends on:

- index memory times the number of replicas;
- SSD for full vectors (286 GB at 100 million) and database storage;
- embedding the corpus once, and again at each model change;
- per query: an embedding call, and any language model calls;
- object storage and transfer for images and sensor history.

## Not decided

- **Images.** The product has no image vectors yet, and their size and recall are unmeasured.
- **Offline or edge sites.** A local subset of the index is possible but not designed.

## Order of work

1. Real embeddings at a few million, to check the synthetic recall figures.
2. pgvector and Qdrant against the same ground truth, then 10 million vectors.
3. Parallel fan-out across processes, with concurrent load and a replica failure.
4. The ingestion pipeline, with duplicate, retry and deletion tests.
