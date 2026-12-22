"""Lightweight token budget estimator and 70% context-pressure checker."""

from __future__ import annotations

from typing import Any


def estimate_tokens(text: str) -> int:
    """Fast heuristic (~4 chars/token) for edge-model budget tracking."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    return sum(estimate_tokens(str(m.get("content", ""))) for m in messages)


def is_context_pressure(used_tokens: int, budget: int, threshold: float = 0.70) -> bool:
    if budget <= 0:
        return False
    return (used_tokens / budget) >= threshold
