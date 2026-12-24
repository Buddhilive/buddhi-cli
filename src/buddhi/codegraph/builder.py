"""Lean repository code-graph builder (`buddhi generate`)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from buddhi.codegraph.extractor import ExtractedEdge, ExtractedNode, extract_file
from buddhi.codegraph.languages import IGNORED_DIRS, detect_language
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path


def build_code_graph(repo_root: Path | str, *, db_path: Path | None = None) -> dict[str, Any]:
    """Scan repository source files and write lean `<repo>/.buddhi/graphs/tree-graph.db`."""
    root = Path(repo_root).resolve()
    out_db = db_path.resolve() if db_path else code_graph_db_path(root)
    nodes: list[ExtractedNode] = []
    edges: list[ExtractedEdge] = []
    files_parsed = 0
    languages: set[str] = set()

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        cur = Path(dirpath)
        for fname in sorted(filenames):
            fpath = cur / fname
            lang = detect_language(fpath)
            if lang is None:
                continue
            rel = fpath.relative_to(root).as_posix()
            extracted = extract_file(fpath, rel, lang)
            if extracted.nodes:
                nodes.extend(extracted.nodes)
                edges.extend(extracted.edges)
                files_parsed += 1
                languages.add(lang)

    store = CodeGraphStore(out_db)
    counts = store.replace_all(root_path=str(root), nodes=nodes, edges=edges)
    return {
        "root": str(root),
        "db_path": str(out_db),
        "files_parsed": files_parsed,
        "languages": sorted(languages),
        "nodes": counts["nodes"],
        "edges": counts["edges"],
    }
