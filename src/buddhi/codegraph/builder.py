"""Parallel buffered bulk & hash-based incremental code-graph builder."""

from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from buddhi.codegraph.communities import compute_louvain_communities
from buddhi.codegraph.extractor import extract_file
from buddhi.codegraph.languages import IGNORED_DIRS, detect_language
from buddhi.codegraph.linker import mine_git_cochanges, resolve_links, synthesize_hierarchy
from buddhi.codegraph.models import (
    ExtractedEdge,
    ExtractedNode,
    FileExtract,
    FileHashRecord,
    RawCall,
    RawImport,
    RawReference,
)
from buddhi.codegraph.registry import register_project
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.hashing import blake2b_bytes
from buddhi.core.paths import code_graph_db_path

AUTO_REFRESH_MAX_DIRTY = 50


def read_git_head(repo_root: Path) -> str:
    """Fast stdlib read of current git HEAD commit hash (no subprocess if possible)."""
    git_head = repo_root / ".git" / "HEAD"
    if git_head.is_file():
        try:
            content = git_head.read_text(encoding="utf-8").strip()
            if not content.startswith("ref:"):
                return content
            ref_file = repo_root / ".git" / content[4:].strip()
            if ref_file.is_file():
                return ref_file.read_text(encoding="utf-8").strip()
        except OSError:
            pass
    if (repo_root / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode == 0:
                return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def _scan_source_files(repo_root: Path) -> list[tuple[Path, str, str]]:
    """Walk repository source files honoring `IGNORED_DIRS`."""
    discovered: list[tuple[Path, str, str]] = []
    for dirpath, dirnames, filenames in os.walk(repo_root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        cur = Path(dirpath)
        for fname in sorted(filenames):
            fpath = cur / fname
            lang = detect_language(fpath)
            if lang is None:
                continue
            rel = fpath.relative_to(repo_root).as_posix()
            discovered.append((fpath, rel, lang))
    return discovered


def _parse_files_parallel(
    items: list[tuple[Path, str, str]],
    *,
    max_workers: int | None = None,
) -> list[FileExtract]:
    """Parse files in parallel worker threads into per-worker in-memory buffers."""
    if not items:
        return []
    workers = max_workers or min(8, max(1, (os.cpu_count() or 2)))
    if len(items) < 8 or workers == 1:
        return [extract_file(fp, rel, lang) for fp, rel, lang in items]

    def _worker(args: tuple[Path, str, str]) -> FileExtract:
        return extract_file(args[0], args[1], args[2])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_worker, items))


def detect_dirty_files(repo_root: Path | str, db_path: Path | None = None) -> dict[str, Any]:
    """Compare working tree files against persisted `file_hashes` (fast mtime+size+blake2b)."""
    root = Path(repo_root).resolve()
    target_db = db_path.resolve() if db_path else code_graph_db_path(root)
    if not target_db.is_file():
        return {"db_exists": False, "dirty_count": 0, "added": [], "modified": [], "deleted": []}

    store = CodeGraphStore(target_db)
    stored = store.load_file_hashes()
    scanned = _scan_source_files(root)
    seen_rels: set[str] = set()
    added: list[str] = []
    modified: list[str] = []

    for fpath, rel, _lang in scanned:
        seen_rels.add(rel)
        prev = stored.get(rel)
        if prev is None:
            added.append(rel)
            continue
        try:
            st = fpath.stat()
            if st.st_mtime_ns == prev.mtime_ns and st.st_size == prev.size_bytes:
                continue
            digest = blake2b_bytes(fpath.read_bytes())
            if digest != prev.content_hash:
                modified.append(rel)
        except OSError:
            modified.append(rel)

    deleted = sorted(set(stored.keys()) - seen_rels)
    head = read_git_head(root)
    built_commit = store.load_meta().get("built_at_commit", "")
    return {
        "db_exists": True,
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "dirty_count": len(added) + len(modified) + len(deleted),
        "head_commit": head,
        "built_at_commit": built_commit,
        "commit_changed": bool(head and built_commit and head != built_commit),
    }


def build_code_graph(
    repo_root: Path | str,
    *,
    db_path: Path | None = None,
    incremental: bool = True,
    include_git_history: bool = True,
    register: bool | None = None,
    max_workers: int | None = None,
) -> dict[str, Any]:
    """Build or incrementally refresh `<repo>/.buddhi/graphs/tree-graph.db` (schema v3)."""
    root = Path(repo_root).resolve()
    default_db = code_graph_db_path(root)
    out_db = db_path.resolve() if db_path else default_db
    should_register = register if register is not None else (out_db == default_db)

    store = CodeGraphStore(out_db)
    scanned = _scan_source_files(root)
    stored_hashes = store.load_file_hashes() if (incremental and out_db.is_file()) else {}

    to_parse: list[tuple[Path, str, str]] = []
    unchanged_hashes: dict[str, FileHashRecord] = {}
    current_rels: set[str] = set()
    languages: set[str] = set()

    for fpath, rel, lang in scanned:
        current_rels.add(rel)
        languages.add(lang)
        prev = stored_hashes.get(rel)
        if prev is not None:
            try:
                st = fpath.stat()
                if st.st_mtime_ns == prev.mtime_ns and st.st_size == prev.size_bytes:
                    unchanged_hashes[rel] = prev
                    continue
                digest = blake2b_bytes(fpath.read_bytes())
                if digest == prev.content_hash:
                    unchanged_hashes[rel] = FileHashRecord(
                        file_path=rel,
                        content_hash=digest,
                        mtime_ns=st.st_mtime_ns,
                        size_bytes=st.st_size,
                        language=lang,
                    )
                    continue
            except OSError:
                pass
        to_parse.append((fpath, rel, lang))

    deleted_files = set(stored_hashes.keys()) - current_rels
    modified_or_new_files = {rel for _, rel, _ in to_parse}
    is_incremental_hit = bool(stored_hashes) and not (not to_parse and not deleted_files and False)

    if is_incremental_hit and not to_parse and not deleted_files:
        # Everything is already up to date
        st_info = store.stats()
        return {
            "root": str(root),
            "db_path": str(out_db),
            "mode": "up_to_date",
            "files_parsed": 0,
            "files_total": len(scanned),
            "files_deleted": 0,
            "languages": sorted(languages),
            "nodes": st_info["nodes"],
            "edges": st_info["edges"],
            "communities": st_info.get("communities", 0),
        }

    # Parse changed/added (or all) files in parallel into in-memory buffers
    extracts = _parse_files_parallel(to_parse, max_workers=max_workers)

    # Merge with unchanged subgraph if incremental
    nodes: list[ExtractedNode] = []
    edges: list[ExtractedEdge] = []
    raw_imports: list[RawImport] = []
    raw_calls: list[RawCall] = []
    raw_refs: list[RawReference] = []
    new_hashes: list[FileHashRecord] = list(unchanged_hashes.values())

    if is_incremental_hit:
        kept_nodes, kept_edges = store.load_all_nodes_edges(
            exclude_files=deleted_files | modified_or_new_files,
            exclude_edge_kinds={"member_of", "file_changes_with"},
        )
        # Drop synthesized hierarchy nodes so we regenerate them cleanly
        nodes.extend(n for n in kept_nodes if n.kind not in {"project", "folder"})
        edges.extend(
            e
            for e in kept_edges
            if not e.source_id.startswith(("project:", "folder:"))
            and not e.target_id.startswith(("project:", "folder:"))
        )

    for ext in extracts:
        if ext.nodes:
            nodes.extend(ext.nodes)
            edges.extend(ext.edges)
            raw_imports.extend(ext.raw_imports)
            raw_calls.extend(ext.raw_calls)
            raw_refs.extend(ext.raw_refs)
        if ext.hash_record is not None:
            new_hashes.append(ext.hash_record)

    # Synthesize project/folder hierarchy & resolve links with confidence cascade
    nodes, edges = synthesize_hierarchy(root, nodes, edges)
    edges = resolve_links(
        nodes=nodes,
        existing_edges=edges,
        raw_imports=raw_imports,
        raw_calls=raw_calls,
        raw_refs=raw_refs,
    )

    if include_git_history:
        edges.extend(mine_git_cochanges(root, nodes))

    # Louvain community partitioning
    communities, member_edges = compute_louvain_communities(nodes, edges)
    edges.extend(member_edges)

    commit = read_git_head(root)
    counts = store.replace_all(
        root_path=str(root),
        nodes=nodes,
        edges=edges,
        file_hashes=new_hashes,
        communities=communities,
        built_at_commit=commit,
        languages=sorted(languages),
    )

    if should_register:
        register_project(
            repo_root=root,
            db_path=out_db,
            nodes=counts["nodes"],
            edges=counts["edges"],
            files=len(scanned),
            languages=sorted(languages),
            commit=commit,
        )

    return {
        "root": str(root),
        "db_path": str(out_db),
        "mode": "incremental" if is_incremental_hit else "full",
        "files_parsed": len(to_parse),
        "files_total": len(scanned),
        "files_deleted": len(deleted_files),
        "languages": sorted(languages),
        "nodes": counts["nodes"],
        "edges": counts["edges"],
        "communities": counts["communities"],
        "built_at_commit": commit,
    }


def ensure_fresh_graph(
    repo_root: Path | str,
    *,
    db_path: Path | None = None,
    max_auto_dirty: int = AUTO_REFRESH_MAX_DIRTY,
) -> dict[str, Any]:
    """Auto-build if missing, or incrementally refresh when `<= max_auto_dirty` files are dirty."""
    root = Path(repo_root).resolve()
    target_db = db_path.resolve() if db_path else code_graph_db_path(root)
    if not target_db.is_file():
        res = build_code_graph(root, db_path=target_db, incremental=False)
        return {"refreshed": True, "stale": False, "reason": "auto_built", "summary": res}

    dirty = detect_dirty_files(root, target_db)
    count = int(dirty.get("dirty_count", 0))
    if count == 0:
        return {"refreshed": False, "stale": False, "dirty_count": 0}
    if count <= max_auto_dirty:
        res = build_code_graph(root, db_path=target_db, incremental=True)
        return {
            "refreshed": True,
            "stale": False,
            "reason": "auto_incremental",
            "dirty_count": count,
            "summary": res,
        }
    return {
        "refreshed": False,
        "stale": True,
        "dirty_count": count,
        "message": (
            f"{count} files changed since last index (>{max_auto_dirty}). "
            "Run buddhi_graph(action='index') or `buddhi generate` to refresh."
        ),
    }
