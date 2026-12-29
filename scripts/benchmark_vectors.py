"""Vector search benchmark on synthetic vectors modelled on the project's real embeddings.

    uv run --extra bench python scripts/benchmark_vectors.py --size 100000
    uv run --extra bench python scripts/benchmark_vectors.py --size 1000000

Vectors are generated to disk in batches and exact neighbours are found the same way. Each index
is built and queried in its own process. An index that would not fit in the memory free at that
moment is skipped and recorded as skipped, so that no timing includes swapping.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from turbine_integrity_copilot.retrieval.sharded import ShardedIndex  # noqa: E402

DIM, TOP_K, QUERIES, BATCH, SITES = 768, 10, 200, 50_000, 20
HNSW_M, EF_CONSTRUCTION, PQ_BYTES, RERANK = 32, 200, 96, 100
# Index name -> (rough bytes per vector while building, search settings to report).
METHODS = {
    "exact": (DIM * 4, [None]),
    "hnsw": (DIM * 4 + HNSW_M * 2 * 4 + 64, [64, 256]),
    "hnsw_sq8": (DIM + HNSW_M * 2 * 4 + 64, [64, 256]),
    "ivfpq": (PQ_BYTES + 16, [16, 64]),
    "ivfpq_sharded": (PQ_BYTES + 16, [16, 64]),
}


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.linalg.norm(x, axis=1, keepdims=True)


class Generator:
    """Clusters between pairs of real embeddings, with noise along their principal directions."""

    def __init__(self, size: int) -> None:
        with np.load(ROOT / "data/embeddings/gemini-embedding-2-768.npz") as data:
            real = unit(
                np.concatenate(
                    [data[k].reshape(-1, DIM) for k in data.files if data[k].dtype.kind == "f"]
                ).astype("float32")
            )
        similar = real @ real.T
        np.fill_diagonal(similar, -1)
        self.real_neighbour = float(np.median(similar.max(axis=1)))
        centred = real - real.mean(axis=0)
        _, s, vt = np.linalg.svd(centred, full_matrices=False)
        self.directions = (vt * (s / math.sqrt(len(real)))[:, None]).astype("float32")
        rng = np.random.default_rng(1)
        clusters = max(100, size // 500)
        a, b = rng.integers(0, len(real), (2, clusters))
        mix = rng.random((clusters, 1), dtype="float32")
        self.centres = unit(mix * real[a] + (1 - mix) * real[b] + 0.5 * self._noise(rng, clusters))
        # Noise length that makes two points of a cluster as alike as real nearest neighbours.
        self.scale = math.sqrt(1 / self.real_neighbour - 1)

    def _noise(self, rng: np.random.Generator, n: int) -> np.ndarray:
        noise = rng.standard_normal((n, len(self.directions)), dtype="float32") @ self.directions
        return unit(noise)

    def batch(self, seed: int, n: int) -> np.ndarray:
        rng = np.random.default_rng(seed)
        centres = self.centres[rng.integers(0, len(self.centres), n)]
        return unit(centres + self.scale * self._noise(rng, n)).astype("float32")


def sites_of(size: int) -> np.ndarray:
    return np.random.default_rng(2).integers(0, SITES, size).astype("int16")


def build_data(size: int, folder: Path) -> dict:
    """Write vectors and queries, then exact neighbours: unfiltered and for one site."""
    folder.mkdir(parents=True, exist_ok=True)
    done = folder / "data.json"
    if done.is_file():
        return json.loads(done.read_text())
    generator = Generator(size)
    queries = generator.batch(10_000_019, QUERIES)
    np.save(folder / "queries.npy", queries)
    sites = sites_of(size)
    best = {
        name: (np.full((QUERIES, TOP_K), -2.0, "float32"), np.zeros((QUERIES, TOP_K), "int64"))
        for name in ("all", "site")
    }
    started = time.perf_counter()
    with (folder / "vectors.f32").open("wb") as handle:
        for number, first in enumerate(range(0, size, BATCH)):
            x = generator.batch(100 + number, min(BATCH, size - first))
            x.tofile(handle)
            ids = np.arange(first, first + len(x))
            for name, keep in (("all", slice(None)), ("site", sites[ids] == 3)):
                scores = queries @ x[keep].T
                held_scores, held_ids = best[name]
                merged = np.concatenate([held_scores, scores], axis=1)
                merged_ids = np.concatenate(
                    [held_ids, np.broadcast_to(ids[keep], scores.shape)], axis=1
                )
                order = np.argsort(-merged, axis=1)[:, :TOP_K]
                best[name] = (
                    np.take_along_axis(merged, order, 1),
                    np.take_along_axis(merged_ids, order, 1),
                )
    np.savez(folder / "truth.npz", all=best["all"][1], site=best["site"][1])
    sample = generator.batch(100, 5000)
    similar = sample[:500] @ sample.T
    similar[np.arange(500), np.arange(500)] = -1
    info = {
        "size": size,
        "dim": DIM,
        "queries": QUERIES,
        "generate_and_exact_seconds": round(time.perf_counter() - started, 1),
        "real_nearest_neighbour_cosine": round(generator.real_neighbour, 3),
        "synthetic_nearest_in_5000_cosine": round(float(np.median(similar.max(axis=1))), 3),
    }
    done.write_text(json.dumps(info))
    return info


def vectors(folder: Path, size: int) -> np.ndarray:
    return np.memmap(folder / "vectors.f32", "float32", "r", shape=(size, DIM))


def add_in_batches(index, folder: Path, size: int, keep: np.ndarray | None = None) -> None:
    """Read the file a batch at a time, so the process holds the index and not a mapped copy."""
    for first in range(0, size, BATCH):
        count = min(BATCH, size - first)
        x = np.fromfile(folder / "vectors.f32", "float32", count * DIM, offset=first * DIM * 4)
        x = x.reshape(count, DIM)
        if keep is None:
            index.add(x)
        else:
            chosen = keep[(keep >= first) & (keep < first + count)]
            index.add_with_ids(x[chosen - first], chosen)


def train_ivfpq(faiss, data: np.ndarray, size: int):
    lists = 1024 if size < 500_000 else 4096
    quantiser = faiss.IndexFlatIP(DIM)
    index = faiss.IndexIVFPQ(quantiser, DIM, lists, PQ_BYTES, 8, faiss.METRIC_INNER_PRODUCT)
    sample = np.random.default_rng(3).choice(size, min(size, 40 * lists), replace=False)
    index.train(np.ascontiguousarray(data[np.sort(sample)]))
    return index, quantiser, lists


def rerank(data: np.ndarray, query: np.ndarray, ids: np.ndarray, k: int):
    ids = ids[ids >= 0]
    scores = np.asarray(data[np.sort(ids)]) @ query
    order = np.argsort(-scores)[:k]
    return [(float(scores[i]), int(np.sort(ids)[i])) for i in order]


def run_method(name: str, size: int, folder: Path) -> dict:
    """Build one index, then measure recall and single-thread latency for each setting."""
    import faiss

    process = psutil.Process()
    data = vectors(folder, size)
    queries = np.load(folder / "queries.npy")
    with np.load(folder / "truth.npz") as truth_file:
        truth = {k: truth_file[k] for k in truth_file.files}
    sites = sites_of(size)
    before = process.memory_info().rss
    started = time.perf_counter()
    shards = {}
    if name == "exact":
        index = faiss.IndexFlatIP(DIM)
        add_in_batches(index, folder, size)
    elif name in ("hnsw", "hnsw_sq8"):
        if name == "hnsw":
            index = faiss.IndexHNSWFlat(DIM, HNSW_M, faiss.METRIC_INNER_PRODUCT)
        else:
            index = faiss.IndexHNSWSQ(
                DIM, faiss.ScalarQuantizer.QT_8bit, HNSW_M, faiss.METRIC_INNER_PRODUCT
            )
            index.train(np.ascontiguousarray(data[: min(size, 50_000)]))
        index.hnsw.efConstruction = EF_CONSTRUCTION
        add_in_batches(index, folder, size)
    elif name == "ivfpq":
        index, quantiser, _ = train_ivfpq(faiss, data, size)
        add_in_batches(index, folder, size, np.arange(size))
    else:  # one IVF-PQ per site, all sharing one trained quantiser and codebook
        trained, quantiser, _ = train_ivfpq(faiss, data, size)
        for site in range(SITES):
            shard = faiss.clone_index(trained)
            add_in_batches(shard, folder, size, np.flatnonzero(sites == site))
            shards[site] = shard
        index = None
    build_seconds = time.perf_counter() - started
    parts = shards.values() if shards else [index]
    index_bytes = sum(len(faiss.serialize_index(p)) for p in parts) if size <= 100_000 else None
    if index_bytes is None:
        path = folder / "index.tmp"
        index_bytes = 0
        for part in parts:
            faiss.write_index(part, str(path))
            index_bytes += path.stat().st_size
        path.unlink()
    memory = process.memory_info().rss - before
    faiss.omp_set_num_threads(1)

    settings = []
    for setting in METHODS[name][1]:
        row: dict = {}
        if name.startswith("hnsw"):
            row["ef_search"] = setting
        elif name.startswith("ivfpq"):
            row["nprobe"], row["rerank"] = setting, RERANK
        for scope in ("all", "site"):
            selector = None
            if scope == "site":
                selector = faiss.IDSelectorBatch(np.flatnonzero(sites == 3).astype("int64"))
            params = None
            if name.startswith("hnsw"):
                params = faiss.SearchParametersHNSW(efSearch=setting)
            elif name.startswith("ivfpq"):
                params = faiss.SearchParametersIVF(nprobe=setting)
            if selector is not None and not shards:
                params = params or faiss.SearchParameters()
                params.sel = selector

            def one(part, query, k, params=params):
                if name.startswith("ivfpq"):
                    _, ids = part.search(query[None], RERANK, params=params)
                    return rerank(data, query, ids[0], k)
                scores, ids = part.search(query[None], k, params=params)
                return [
                    (float(s), int(i)) for s, i in zip(scores[0], ids[0], strict=True) if i >= 0
                ]

            if shards:
                sharded = ShardedIndex(
                    {k: (lambda q, n, part=v: one(part, q, n)) for k, v in shards.items()}
                )
                keys = [3] if scope == "site" else None
                search = lambda q: sharded.search(q, TOP_K, keys)  # noqa: B023, E731
            else:
                search = lambda q: one(index, q, TOP_K)  # noqa: B023, E731
            for query in queries[:20]:  # warm the caches
                search(query)
            times, hits = [], 0
            for i, query in enumerate(queries):
                t = time.perf_counter()
                found = search(query)
                times.append((time.perf_counter() - t) * 1000)
                hits += len({j for _, j in found} & set(truth[scope][i].tolist()))
            suffix = "" if scope == "all" else "_filtered"
            row[f"recall_at_10{suffix}"] = round(hits / (QUERIES * TOP_K), 4)
            row[f"p50_ms{suffix}"] = round(float(np.percentile(times, 50)), 2)
            row[f"p95_ms{suffix}"] = round(float(np.percentile(times, 95)), 2)
        settings.append(row)
    return {
        "index": name,
        "build_seconds": round(build_seconds, 1),
        "index_mb": round(index_bytes / 2**20),
        "process_memory_growth_mb": round(memory / 2**20),
        # IVF-PQ re-ranks against the full vectors, which must be kept as well as the index.
        "vectors_needed_at_query_mb": (
            round(size * DIM * 4 / 2**20) if name.startswith("ivfpq") else 0
        ),
        "settings": settings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=100_000)
    parser.add_argument("--methods", default=",".join(METHODS))
    parser.add_argument("--only", help=argparse.SUPPRESS)
    args = parser.parse_args()
    folder = ROOT / "data/raw/bench" / str(args.size)
    if args.only:
        print(json.dumps(run_method(args.only, args.size, folder)))
        return 0

    info = build_data(args.size, folder)
    print(json.dumps(info))
    results = []
    for name in args.methods.split(","):
        needed = args.size * METHODS[name][0] * 1.15 + 250 * 2**20
        free = psutil.virtual_memory().available
        if needed > free:
            result = {
                "index": name,
                "skipped": f"needs about {needed / 2**30:.1f} GB, {free / 2**30:.1f} GB free",
            }
        else:
            run = subprocess.run(
                [sys.executable, __file__, "--size", str(args.size), "--only", name],
                capture_output=True,
                text=True,
                cwd=ROOT,
            )
            if run.returncode:
                result = {"index": name, "failed": run.stderr.strip().splitlines()[-1][:300]}
            else:
                result = json.loads(run.stdout.strip().splitlines()[-1])
            result["free_gb_before"] = round(free / 2**30, 1)
        results.append(result)
        print(json.dumps(result), flush=True)

    import faiss

    report = info | {
        "date": datetime.now(UTC).date().isoformat(),
        "top_k": TOP_K,
        "filter": f"one of {SITES} sites, about {100 // SITES}% of vectors",
        "machine": {
            "cpu": platform.processor(),
            "cores": psutil.cpu_count(logical=False),
            "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
            "os": platform.system(),
        },
        "faiss": faiss.__version__,
        "settings": {
            "hnsw_m": HNSW_M,
            "ef_construction": EF_CONSTRUCTION,
            "pq_bytes": PQ_BYTES,
            "rerank": RERANK,
            "query_threads": 1,
        },
        "results": results,
    }
    out = ROOT / "eval" / f"vector_benchmark_{args.size}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
