"""Lean OKF v0.2 memory concept models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

MEMORY_KINDS: tuple[str, ...] = (
    "decision",
    "convention",
    "preference",
    "feedback",
    "learning",
    "sdd",
)


@dataclass(slots=True)
class MemoryNode:
    """Single OKF v0.2 markdown concept note under `.agents/memory/`."""

    id: str
    kind: str
    title: str
    summary: str
    body: str
    tags: list[str] = field(default_factory=list)
    path_globs: list[str] = field(default_factory=list)
    rel_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "summary": self.summary,
            "tags": list(self.tags),
            "path_globs": list(self.path_globs),
            "rel_path": self.rel_path,
        }
