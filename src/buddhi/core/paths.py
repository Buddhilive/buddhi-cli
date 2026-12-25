"""Canonical path and deterministic repository ID helpers."""

from __future__ import annotations

import hashlib
from pathlib import Path


def resolve_repo_root(start: Path | str | None = None) -> Path:
    """Walk upward to locate the nearest `.git` or `.buddhi` marker, else return start."""
    base = Path(start).expanduser().resolve() if start else Path.cwd().resolve()
    if base.is_file():
        base = base.parent
    for candidate in (base, *base.parents):
        if (candidate / ".git").exists() or (candidate / ".buddhi").exists():
            return candidate
    return base


def compute_repo_id(repo_root: Path | str) -> str:
    """Compute a stable 12-hex-char ID for a repository root path."""
    normalized = str(Path(repo_root).resolve()).replace("\\", "/").casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def code_graph_db_path(repo_root: Path | str) -> Path:
    """Return standard per-repo code graph database path."""
    return Path(repo_root).resolve() / ".buddhi" / "graphs" / "tree-graph.db"
