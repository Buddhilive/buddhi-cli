"""Local embedding providers for ``buddhi.core`` (deterministic fallback + EmbeddingGemma 2 hook)."""

from __future__ import annotations

import hashlib
import math
import re
import struct
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol, runtime_checkable

from buddhi.core.db import ALLOWED_EMBEDDING_DIMS, DEFAULT_EMBEDDING_DIM
from buddhi.core.errors import CoreError

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _validate_dim(dimension: int) -> int:
    if (
        isinstance(dimension, bool)
        or not isinstance(dimension, int)
        or dimension not in ALLOWED_EMBEDDING_DIMS
    ):
        allowed = ", ".join(str(d) for d in ALLOWED_EMBEDDING_DIMS)
        raise ValueError(f"dimension must be one of ({allowed}), got {dimension!r}")
    return dimension


def serialize_f32(vector: Sequence[float]) -> bytes:
    """Pack a sequence of floats into little-endian float32 bytes for ``sqlite-vec``."""
    return struct.pack(f"<{len(vector)}f", *vector)


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol implemented by local and test embedding providers."""

    @property
    def dimension(self) -> int: ...

    @property
    def model_name(self) -> str: ...

    def embed(self, text: str) -> list[float]: ...

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]: ...


class HashTFIDFEmbeddingProvider:
    """Deterministic offline hash/TF-IDF embedding provider (zero external weights).

    Uses ``blake2b`` signed-bucket hashing over lowercased word unigrams and
    character 3-grams with sublinear term frequency and L2 normalization so
    results are identical across processes, OSes, and ``PYTHONHASHSEED`` values.
    """

    def __init__(self, dimension: int = DEFAULT_EMBEDDING_DIM) -> None:
        self._dimension = _validate_dim(dimension)
        self._model_name = f"hash-tfidf-{self._dimension}"

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return self._model_name

    def _tokenize(self, text: str) -> Counter[str]:
        tokens: Counter[str] = Counter()
        for word in _TOKEN_RE.findall(text.lower()):
            tokens[f"w:{word}"] += 1
            if len(word) >= 3:
                for idx in range(len(word) - 2):
                    tokens[f"c:{word[idx : idx + 3]}"] += 1
        return tokens

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self._dimension
        counts = self._tokenize(text)
        if not counts:
            return vec

        for feature, freq in counts.items():
            weight = 1.0 + math.log(freq)
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            hashed = int.from_bytes(digest, "little", signed=False)
            bucket = hashed % self._dimension
            sign = 1.0 if ((hashed >> 63) & 1) == 0 else -1.0
            vec[bucket] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0.0:
            vec = [v / norm for v in vec]
        return vec

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


class EmbeddingGemma2Provider:
    """Optional local EmbeddingGemma 2 hook (no network calls, no mandatory weights)."""

    def __init__(
        self,
        *,
        model_path: Path | None = None,
        dimension: int = DEFAULT_EMBEDDING_DIM,
        embed_fn: Callable[[Sequence[str]], list[list[float]]] | None = None,
    ) -> None:
        self._dimension = _validate_dim(dimension)
        self.model_path = model_path
        self._embed_fn = embed_fn
        self._model_name = "embedding-gemma-2"

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def model_name(self) -> str:
        return self._model_name

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        if self._embed_fn is None:
            raise CoreError(
                "EmbeddingGemma 2 local backend is not configured. "
                "Provide embed_fn/local model weights or use HashTFIDFEmbeddingProvider."
            )
        vectors = self._embed_fn(texts)
        for vec in vectors:
            if len(vec) != self._dimension:
                raise CoreError(
                    f"EmbeddingGemma 2 returned vector of length {len(vec)}, expected {self._dimension}."
                )
        return vectors

    def embed(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]


def create_embedding_provider(
    *,
    backend: str | None = None,
    dimension: int = DEFAULT_EMBEDDING_DIM,
) -> EmbeddingProvider:
    """Create the configured embedding provider (``hash`` default or ``gemma2``)."""
    import os

    raw = (
        (
            backend
            if backend is not None
            else os.environ.get("BUDDHI_EMBEDDING_BACKEND", "hash")
        )
        .strip()
        .lower()
    )
    if raw in ("", "hash", "hash-tfidf"):
        return HashTFIDFEmbeddingProvider(dimension=dimension)
    if raw in ("gemma2", "embedding-gemma-2", "embedding_gemma_2"):
        model_path_raw = os.environ.get("BUDDHI_EMBEDDING_MODEL_PATH", "").strip()
        model_path = Path(model_path_raw) if model_path_raw else None
        return EmbeddingGemma2Provider(model_path=model_path, dimension=dimension)
    raise ValueError(
        f"Unsupported BUDDHI_EMBEDDING_BACKEND {raw!r}; expected 'hash' or 'gemma2'."
    )
