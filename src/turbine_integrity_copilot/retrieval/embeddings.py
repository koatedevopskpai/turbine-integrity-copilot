"""Text embeddings with a committed cache, so evaluation and CI need no credentials."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from turbine_integrity_copilot.config import REPO_ROOT, load_model_config

TARGET = "gemini-embedding-2"
CACHE_PATH = REPO_ROOT / "data" / "embeddings" / "gemini-embedding-2-768.npz"
ATTEMPTS = 5
WORKERS = 8

EmbedOne = Callable[[str], Sequence[float]]


# gemini-embedding-2 has no task_type field; the task is written into the input.
def format_query(query: str) -> str:
    return f"task: search result | query: {query}"


def format_document(title: str, text: str) -> str:
    return f"title: {title or 'none'} | text: {text}"


def key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def vertex_embedder() -> EmbedOne:
    """One input per call: a list of strings would return a single combined vector."""
    import os

    from google import genai
    from google.genai import types

    config = load_model_config()
    target = config.target(TARGET)
    provider = config.providers[target.provider]
    project = os.environ.get(provider.project_env or "", "").strip()
    if not project:
        raise RuntimeError(f"{provider.project_env} is not set; cannot embed uncached text")
    location = os.environ.get(provider.location_env or "", "").strip() or provider.default_location
    client = genai.Client(vertexai=True, project=project, location=location)
    settings = types.EmbedContentConfig(output_dimensionality=target.dimensions)

    def embed(text: str) -> Sequence[float]:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                response = client.models.embed_content(
                    model=target.model, contents=text, config=settings
                )
                return response.embeddings[0].values
            except Exception:  # noqa: BLE001 - rate limits and transient errors are retried
                if attempt == ATTEMPTS:
                    raise
                time.sleep(2**attempt)
        raise AssertionError("unreachable")

    return embed


class EmbeddingCache:
    """Unit vectors keyed by the hash of the exact input text."""

    def __init__(self, path: Path = CACHE_PATH, embed: EmbedOne | None = None) -> None:
        self.path = path
        self._embed = embed
        self._vectors: dict[str, np.ndarray] = {}
        if path.exists():
            with np.load(path) as stored:
                self._vectors = dict(zip(stored["keys"].tolist(), stored["vectors"], strict=True))

    def __len__(self) -> int:
        return len(self._vectors)

    def _unit(self, text: str) -> np.ndarray:
        if self._embed is None:
            self._embed = vertex_embedder()
        vector = np.asarray(self._embed(text), dtype=np.float32)
        norm = np.linalg.norm(vector)
        if not norm > 0:
            raise ValueError("embedding has no direction")
        return vector / norm

    def get_many(self, texts: Sequence[str]) -> np.ndarray:
        missing = list({key(t): t for t in texts if key(t) not in self._vectors}.values())
        if missing:
            first = self._unit(missing[0])  # creates the client once, before the threads start
            with ThreadPoolExecutor(WORKERS) as pool:
                rest = list(pool.map(self._unit, missing[1:]))
            for text, vector in zip(missing, [first, *rest], strict=True):
                self._vectors[key(text)] = vector
        return np.stack([self._vectors[key(t)] for t in texts])

    def save(self, keep: Sequence[str]) -> None:
        """Write only the inputs still in use, in a stable order."""
        keys = sorted({key(t) for t in keep})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            self.path, keys=np.array(keys), vectors=np.stack([self._vectors[k] for k in keys])
        )
