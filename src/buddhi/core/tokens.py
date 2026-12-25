"""Deterministic zero-dependency local token estimation."""

from __future__ import annotations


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
