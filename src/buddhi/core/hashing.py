"""Canonical SHA-256, XXH3/BLAKE2b hashing, and ISO UTC timestamps."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

try:
    import xxhash as _xxhash  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional speedup
    _xxhash = None


def sha256_bytes(data: bytes) -> str:
    """Return lowercase SHA-256 hex digest for raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    """Return lowercase SHA-256 hex digest for normalized UTF-8 text."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return sha256_bytes(normalized.encode("utf-8"))


def blake2b_bytes(data: bytes, *, digest_size: int = 16) -> str:
    """Return fast lowercase BLAKE2b hex digest for raw bytes."""
    return hashlib.blake2b(data, digest_size=digest_size).hexdigest()


def xxh3_bytes(data: bytes) -> str:
    """Return fast XXH3-64 hex digest when `xxhash` is installed, else BLAKE2b-16."""
    if _xxhash is not None:
        return str(_xxhash.xxh3_64_hexdigest(data))
    return blake2b_bytes(data, digest_size=16)


def utc_now_iso() -> str:
    """Return compact UTC ISO-8601 timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
