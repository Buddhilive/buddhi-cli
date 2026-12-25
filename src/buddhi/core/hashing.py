"""Canonical SHA-256 hashing and ISO UTC timestamps."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone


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


def utc_now_iso() -> str:
    """Return compact UTC ISO-8601 timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
