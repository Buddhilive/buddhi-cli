"""Canonical path and deterministic repository scope helpers."""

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


def repo_scope_for(repo_root: Path | str) -> str:
    """Return canonical capability scope string `repo:<12-hex>`."""
    return f"repo:{compute_repo_id(repo_root)}"


def make_capability_id(scope: str, cap_type: str, name: str) -> str:
    """Build canonical capability ID (`global:<type>:<name>` or `repo:<id>:<type>:<name>`)."""
    return f"{scope}:{cap_type}:{name}"


def code_graph_db_path(repo_root: Path | str) -> Path:
    """Return standard per-repo code graph database path."""
    return Path(repo_root).resolve() / ".buddhi" / "graphs" / "tree-graph.db"
