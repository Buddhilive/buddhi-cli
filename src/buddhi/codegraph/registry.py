"""Lightweight global project registry for per-repo code graphs."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from buddhi.core.hashing import utc_now_iso
from buddhi.core.paths import compute_repo_id


def registry_path() -> Path:
    """Return `~/.buddhi/codegraph_projects.json` respecting `BUDDHI_HOME`."""
    env_home = os.environ.get("BUDDHI_HOME")
    base = Path(env_home).expanduser() if env_home else Path.home() / ".buddhi"
    return (base / "codegraph_projects.json").resolve()


def _load_registry() -> dict[str, dict[str, Any]]:
    path = registry_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)}
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return {}


def _save_registry(data: dict[str, dict[str, Any]]) -> None:
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def register_project(
    *,
    repo_root: Path | str,
    db_path: Path | str,
    nodes: int,
    edges: int,
    files: int,
    languages: list[str],
    commit: str | None = None,
) -> dict[str, Any]:
    """Record or update an indexed repository in the global project registry."""
    root = Path(repo_root).resolve()
    repo_id = compute_repo_id(root)
    entry: dict[str, Any] = {
        "repo_id": repo_id,
        "root_path": str(root),
        "db_path": str(Path(db_path).resolve()),
        "nodes": int(nodes),
        "edges": int(edges),
        "files": int(files),
        "languages": sorted(set(languages)),
        "built_at_commit": commit or "",
        "updated_at": utc_now_iso(),
    }
    data = _load_registry()
    data[repo_id] = entry
    _save_registry(data)
    return entry


def list_projects() -> list[dict[str, Any]]:
    """List registered repositories ordered by most recently updated."""
    data = _load_registry()
    items: list[dict[str, Any]] = []
    for entry in data.values():
        db_p = Path(str(entry.get("db_path", "")))
        items.append({**entry, "db_exists": db_p.is_file()})
    items.sort(key=lambda r: str(r.get("updated_at", "")), reverse=True)
    return items


def delete_project(repo_id_or_path: str, *, remove_db: bool = True) -> dict[str, Any]:
    """Remove a repository entry from the registry and optionally delete its DB files."""
    data = _load_registry()
    target_key: str | None = None
    if repo_id_or_path in data:
        target_key = repo_id_or_path
    else:
        cand_id = compute_repo_id(repo_id_or_path)
        if cand_id in data:
            target_key = cand_id
        else:
            norm = str(Path(repo_id_or_path).resolve()).casefold()
            for key, entry in data.items():
                if str(entry.get("root_path", "")).casefold() == norm:
                    target_key = key
                    break

    if target_key is None:
        return {"deleted": False, "error": f"Project not found: {repo_id_or_path!r}"}

    entry = data.pop(target_key)
    _save_registry(data)

    db_removed = False
    if remove_db:
        db_p = Path(str(entry.get("db_path", "")))
        for suffix in ("", "-wal", "-shm"):
            cand = Path(f"{db_p}{suffix}")
            if cand.is_file():
                try:
                    cand.unlink()
                    if suffix == "":
                        db_removed = True
                except OSError:
                    pass

    return {
        "deleted": True,
        "repo_id": target_key,
        "root_path": entry.get("root_path"),
        "db_removed": db_removed,
    }
