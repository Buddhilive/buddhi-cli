"""Workspace-scoped filesystem tools with realpath containment."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def resolve_in_workspace(workspace: Path, raw_path: str) -> Path:
    ws = Path(os.path.realpath(str(workspace)))
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = ws / candidate
    resolved = Path(os.path.realpath(str(candidate)))
    if not resolved.is_relative_to(ws):
        raise PermissionError(f"Path escapes workspace boundary: {raw_path}")
    return resolved


def tool_read_file(
    workspace: Path, path: str, start_line: int = 1, end_line: int = 400
) -> dict[str, Any]:
    target = resolve_in_workspace(workspace, path)
    if not target.is_file():
        return {"error": f"File not found: {path}"}
    lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    slice_lines = lines[max(0, start_line - 1) : end_line]
    return {"path": str(target.relative_to(workspace.resolve())), "content": "\n".join(slice_lines)}


def tool_write_file(workspace: Path, path: str, content: str) -> dict[str, Any]:
    target = resolve_in_workspace(workspace, path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {
        "path": str(target.relative_to(workspace.resolve())),
        "bytes": len(content.encode("utf-8")),
    }


def tool_list_dir(workspace: Path, path: str = ".") -> dict[str, Any]:
    target = resolve_in_workspace(workspace, path)
    if not target.is_dir():
        return {"error": f"Not a directory: {path}"}
    entries = sorted(
        f"{p.name}/" if p.is_dir() else p.name
        for p in target.iterdir()
        if p.name not in {".git", "node_modules", "__pycache__", "target"}
    )
    return {"path": path, "entries": entries[:200]}


def tool_search_files(workspace: Path, pattern: str, max_hits: int = 50) -> dict[str, Any]:
    ws = workspace.resolve()
    hits: list[str] = []
    for file_path in ws.rglob("*"):
        if not file_path.is_file():
            continue
        if any(
            part in {".git", "node_modules", "__pycache__", "target"} for part in file_path.parts
        ):
            continue
        try:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if pattern in line:
                hits.append(f"{file_path.relative_to(ws).as_posix()}:{idx}: {line[:160]}")
                if len(hits) >= max_hits:
                    return {"pattern": pattern, "hits": hits, "truncated": True}
    return {"pattern": pattern, "hits": hits, "truncated": False}
