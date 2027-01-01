"""Deterministic local token counting and estimation."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Any


@lru_cache(maxsize=1)
def _get_tiktoken_encoder() -> Any | None:
    try:
        import tiktoken

        return tiktoken.get_encoding("o200k_base")
    except Exception:
        return None


def estimator_name() -> str:
    """Return active token estimator identifier."""
    return "tiktoken:o200k_base" if _get_tiktoken_encoder() is not None else "heuristic:tw-v1"


def _heuristic_tokens(text: str) -> int:
    """Estimate tokens: ASCII ~4 chars/tok, non-ASCII/CJK/emoji/box rules weighted."""
    ascii_chars = 0
    other = 0.0
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        cp = ord(ch)
        if cp < 0x80:
            ascii_chars += 1
            i += 1
            continue
        run = 1
        while i + run < n and ord(text[i + run]) == cp:
            run += 1
        if 0x2300 <= cp <= 0x23FF or cp > 0xFFFF:
            other += run * 2
        elif run >= 4:
            other += math.ceil(run / 8)
        else:
            other += run
        i += run
    return math.ceil(ascii_chars / 4 + other)


def count_tokens(text: str) -> int:
    """Count tokens using tiktoken o200k_base when available, else fast heuristic."""
    if not text:
        return 0
    enc = _get_tiktoken_encoder()
    if enc is not None:
        try:
            return len(enc.encode(text, disallowed_special=()))
        except Exception:
            pass
    return _heuristic_tokens(text)


def estimate_tokens(text: str) -> int:
    """Estimate token count using a fast ~4 chars/token heuristic."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def truncate_to_tokens(text: str, max_tokens: int) -> tuple[str, bool]:
    """Truncate text to approximately max_tokens. Returns (text, was_truncated)."""
    if max_tokens <= 0:
        return "", bool(text)
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text, False
    cutoff = text.rfind("\n", 0, max_chars)
    if cutoff < max_chars // 2:
        cutoff = max_chars
    return text[:cutoff].rstrip() + "\n... [truncated for token budget]", True
