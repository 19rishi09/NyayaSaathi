"""Embeddings for the sections (so the app can search by meaning), with a cache.

Providers
  fake    no network; a hashed bag of words. For tests and for trying the pipeline offline.
  gemini  Google's embedding API over plain HTTP. NOT verified from the build environment (no access to Google
          there). The request/response shape follows Google's public REST description. Before the first big run,
          check it against the current Google AI docs and try `--embed-limit 3`.

Settings come from .env: EMBEDDING_PROVIDER (default gemini), GEMINI_API_KEY, EMBEDDING_MODEL (no default on
purpose: model names change; copy the current one from Google's docs).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
from pathlib import Path
from typing import Callable, Optional, Protocol

from ingest.http import HttpError, post_json
from ingest.sources import CACHE_DIR

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_BATCH = 20
EMBED_MAX_CHARS = int(os.getenv("EMBED_MAX_CHARS", "6000"))  # longer sections are cut for the embedding only


class EmbeddingError(RuntimeError):
    """Embedding failed. The message says what to do."""


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


# ----------------------------------------------------------------------------- providers
class FakeEmbedder:
    """Deterministic hashed bag-of-words vectors (256 numbers, length 1). Similar texts get similar vectors."""

    model = "fake-hash-256"
    dims = 256

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dims
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                digest = hashlib.md5(token.encode()).digest()
                index = int.from_bytes(digest[:4], "big") % self.dims
                vec[index] += 1.0 if digest[4] % 2 == 0 else -1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([round(v / norm, 6) for v in vec])
        return out


class GeminiEmbedder:
    def __init__(
        self,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        post: Callable = post_json,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ):
        model = model or os.getenv("EMBEDDING_MODEL", "").strip()
        api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        if not model:
            raise EmbeddingError(
                "EMBEDDING_MODEL is empty. Put the embedding model name from Google's current docs in backend/.env."
            )
        if not api_key:
            raise EmbeddingError("GEMINI_API_KEY is empty. Put your Google AI Studio key in backend/.env.")
        self.model = model if model.startswith("models/") else f"models/{model}"
        self._key = api_key
        self._post = post
        self._task = task_type

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = {
            "requests": [
                {
                    "model": self.model,
                    "content": {"parts": [{"text": t}]},
                    "taskType": self._task,
                }
                for t in texts
            ]
        }
        try:
            data = self._post(
                f"{GEMINI_BASE}/{self.model}:batchEmbedContents", payload, {"x-goog-api-key": self._key}
            )
        except HttpError as exc:
            raise EmbeddingError(f"The embedding service refused the request ({exc}).") from exc
        vectors = [item.get("values") for item in data.get("embeddings", [])]
        if len(vectors) != len(texts) or any(not v for v in vectors):
            raise EmbeddingError(
                "The embedding service answered in an unexpected shape. Check the model name and the current docs."
            )
        return vectors


def get_embedder(provider: Optional[str] = None) -> Embedder:
    provider = (provider or os.getenv("EMBEDDING_PROVIDER", "gemini")).strip().lower()
    if provider == "fake":
        return FakeEmbedder()
    if provider == "gemini":
        return GeminiEmbedder()
    raise EmbeddingError(f"Unknown EMBEDDING_PROVIDER '{provider}'. Use 'gemini' or 'fake'.")


# ----------------------------------------------------------------------------- cache
class EmbeddingCache:
    """Remembers every vector, keyed by model + text, so re-runs cost nothing and a crash loses nothing."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._data: dict[str, list[float]] = {}
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._data = {}  # a damaged cache is just a cache miss

    @staticmethod
    def key(model: str, text: str) -> str:
        return hashlib.sha256(f"{model}\n{text}".encode("utf-8")).hexdigest()

    def get(self, model: str, text: str) -> Optional[list[float]]:
        return self._data.get(self.key(model, text))

    def put(self, model: str, text: str, vector: list[float]) -> None:
        self._data[self.key(model, text)] = vector

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data), encoding="utf-8")
        os.replace(tmp, self.path)  # never leaves a half-written file

    def __len__(self) -> int:
        return len(self._data)


def cache_for(model: str) -> EmbeddingCache:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", model)
    return EmbeddingCache(CACHE_DIR / f"embeddings_{safe}.json")


def embedding_text(short_name: str, section_no: str, heading: str, text: str) -> str:
    """What gets embedded: the Act, the section number and heading, then the text (cut if very long)."""
    return f"{short_name}, section {section_no}: {heading}\n{text}"[:EMBED_MAX_CHARS]


def embed_all(
    embedder: Embedder,
    texts: list[str],
    cache: EmbeddingCache,
    *,
    batch_size: int = DEFAULT_BATCH,
    pause: float = 0.5,
    sleep: Callable[[float], None] = time.sleep,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> list[list[float]]:
    """Vectors for `texts`, in the same order. Cached texts are not sent again. The cache is saved after every
    batch, so if the run stops (rate limit, no internet) the next run continues where this one ended."""
    results: list[Optional[list[float]]] = [cache.get(embedder.model, t) for t in texts]
    todo = [i for i, v in enumerate(results) if v is None]
    done = 0
    for start in range(0, len(todo), batch_size):
        chunk = todo[start : start + batch_size]
        try:
            vectors = embedder.embed([texts[i] for i in chunk])
        except Exception:
            cache.save()  # keep what we already have
            raise
        for i, vector in zip(chunk, vectors):
            cache.put(embedder.model, texts[i], vector)
            results[i] = vector
        cache.save()
        done += len(chunk)
        if on_progress:
            on_progress(done, len(todo))
        if start + batch_size < len(todo) and pause:
            sleep(pause)
    return results  # type: ignore[return-value]
