"""Accurate token counting using tiktoken o200k_base if available, else TokenWise heuristic."""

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
    """TokenWise-style estimate: ASCII ~4 chars/tok, non-ASCII/CJK/emoji/box rules weighted."""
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
