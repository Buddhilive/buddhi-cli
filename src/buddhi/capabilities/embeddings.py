"""Pluggable local embedding providers with pure-Python TF-IDF / char n-gram fallback."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Sequence
from typing import Protocol

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}")


class EmbeddingProvider(Protocol):
    """Interface for local zero-egress embedding providers."""

    provider_id: str

    def fit_corpus(self, docs: Sequence[tuple[str, str]]) -> None: ...

    def embed(self, text: str) -> dict[str, float]: ...


def tokenize_terms(text: str) -> list[str]:
    """Extract normalized word unigrams, word bigrams, and char 3-5-grams."""
    lowered = text.lower()
    words = _WORD_RE.findall(lowered)
    tokens: list[str] = []
    tokens.extend(words)
    # Split snake/kebab compounds so sub-words also match
    for word in words:
        if "_" in word or "-" in word:
            for part in re.split(r"[_-]+", word):
                if len(part) >= 2:
                    tokens.append(part)
    # Word bigrams (capped to bound vector width)
    for i in range(min(len(words) - 1, 64)):
        tokens.append(f"{words[i]}::{words[i + 1]}")
    # Character 3-5-grams for fuzzy/typo resilience
    for word in words[:96]:
        if len(word) < 3:
            continue
        padded = word[:24]
        for n in (3, 4, 5):
            if len(padded) >= n:
                for i in range(len(padded) - n + 1):
                    tokens.append(f"c{n}:{padded[i : i + n]}")
    return tokens


class TfidfNgramProvider:
    """Deterministic zero-dependency sparse TF-IDF + character n-gram vectorizer."""

    provider_id: str = "tfidf-ngram-v1"

    def __init__(self, max_terms: int = 256) -> None:
        self.max_terms = max_terms
        self._idf: dict[str, float] = {}
        self._doc_count: int = 0

    def fit_corpus(self, docs: Sequence[tuple[str, str]]) -> None:
        """Compute smoothed IDF weights from (node_id, text) pairs."""
        df: Counter[str] = Counter()
        total = len(docs)
        for _node_id, text in docs:
            unique_terms = set(tokenize_terms(text))
            for term in unique_terms:
                df[term] += 1
        self._doc_count = total
        self._idf = {
            term: math.log((1.0 + total) / (1.0 + count)) + 1.0
            for term, count in df.items()
        }

    def embed(self, text: str) -> dict[str, float]:
        """Return an L2-normalized sparse term-weight vector."""
        tokens = tokenize_terms(text)
        if not tokens:
            return {}
        counts = Counter(tokens)
        weighted: dict[str, float] = {}
        for term, tf in counts.items():
            idf = self._idf.get(term, 1.5)
            # Sublinear TF damping keeps long skill markdown from dominating short queries
            weighted[term] = (1.0 + math.log(tf)) * idf
        if len(weighted) > self.max_terms:
            top = sorted(weighted.items(), key=lambda kv: kv[1], reverse=True)[: self.max_terms]
            weighted = dict(top)
        norm = math.sqrt(sum(v * v for v in weighted.values()))
        if norm <= 0.0:
            return {}
        return {k: round(v / norm, 6) for k, v in weighted.items()}


def encode_sparse_vector(vec: dict[str, float]) -> tuple[bytes, float]:
    """Serialize sparse vector to UTF-8 JSON bytes and return (blob, l2_norm)."""
    norm = math.sqrt(sum(v * v for v in vec.values())) if vec else 0.0
    blob = json.dumps(vec, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return blob, norm


def decode_sparse_vector(blob: bytes) -> dict[str, float]:
    """Deserialize sparse vector from UTF-8 JSON bytes."""
    if not blob:
        return {}
    data = json.loads(blob.decode("utf-8"))
    if not isinstance(data, dict):
        return {}
    return {str(k): float(v) for k, v in data.items()}


def cosine_sparse(
    query_vec: dict[str, float],
    doc_vec: dict[str, float],
    *,
    query_norm: float = 0.0,
    doc_norm: float = 0.0,
) -> float:
    """Compute cosine similarity between two sparse vectors."""
    if not query_vec or not doc_vec:
        return 0.0
    if len(query_vec) > len(doc_vec):
        smaller, larger = doc_vec, query_vec
    else:
        smaller, larger = query_vec, doc_vec
    dot = 0.0
    for term, weight in smaller.items():
        other = larger.get(term)
        if other is not None:
            dot += weight * other
    if dot <= 0.0:
        return 0.0
    q_n = query_norm if query_norm > 0.0 else math.sqrt(sum(v * v for v in query_vec.values()))
    d_n = doc_norm if doc_norm > 0.0 else math.sqrt(sum(v * v for v in doc_vec.values()))
    denom = q_n * d_n
    if denom <= 0.0:
        return 0.0
    return min(1.0, max(0.0, dot / denom))
