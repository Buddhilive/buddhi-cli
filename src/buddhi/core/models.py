"""Core domain models for BuddhiAI CLI v3.0.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class InitReport:
    """Structured report emitted by `buddhi init` and `--dry-run`."""

    dry_run: bool
    repo_root: str
    copied: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    backed_up: list[str] = field(default_factory=list)
    preserved: list[str] = field(default_factory=list)
    skipped_symlinks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "repo_root": self.repo_root,
            "copied": list(self.copied),
            "updated": list(self.updated),
            "skipped": list(self.skipped),
            "removed": list(self.removed),
            "backed_up": list(self.backed_up),
            "preserved": list(self.preserved),
            "skipped_symlinks": list(self.skipped_symlinks),
            "warnings": list(self.warnings),
        }
