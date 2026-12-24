"""Lean OKF v0.2 memory store reading/writing `.agents/memory/`."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

import yaml

from buddhi.memory.models import MEMORY_KINDS, MemoryNode

KIND_FOLDERS: dict[str, str] = {
    "decision": "decisions",
    "convention": "conventions",
    "preference": "preferences",
    "feedback": "feedback",
    "learning": "learnings",
    "sdd": "sdd",
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:56] or "note"


def _parse_note(path: Path, root: Path, kind_hint: str) -> MemoryNode | None:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    meta: dict[str, Any] = {}
    body = raw
    norm = raw.replace("\r\n", "\n")
    if norm.startswith("---\n"):
        end = norm.find("\n---\n", 4)
        if end != -1:
            loaded = yaml.safe_load(norm[4:end])
            if isinstance(loaded, dict):
                meta = loaded
            body = norm[end + 5 :].lstrip("\n")
    title = str(meta.get("title") or path.stem.replace("-", " ").title())
    summary = str(meta.get("summary") or (body.splitlines()[0][:200] if body.splitlines() else ""))
    tags = [str(t) for t in meta.get("tags", [])] if isinstance(meta.get("tags"), list) else []
    globs = (
        [str(g) for g in meta.get("path_globs", [])]
        if isinstance(meta.get("path_globs"), list)
        else []
    )
    node_id = str(meta.get("id") or path.stem)
    kind = str(meta.get("kind") or kind_hint)
    return MemoryNode(
        id=node_id,
        kind=kind,
        title=title,
        summary=summary,
        body=body,
        tags=tags,
        path_globs=globs,
        rel_path=path.relative_to(root).as_posix(),
    )


class MemoryStore:
    """File-backed OKF v0.2 memory store inside `<repo>/.agents/memory/`."""

    def __init__(self, repo_root: Path | str) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.memory_dir = self.repo_root / ".agents" / "memory"

    def list_nodes(self, *, kind: str | None = None) -> list[MemoryNode]:
        if not self.memory_dir.is_dir():
            return []
        nodes: list[MemoryNode] = []
        folders = (
            [(kind, KIND_FOLDERS[kind])]
            if kind and kind in KIND_FOLDERS
            else list(KIND_FOLDERS.items())
        )
        for k_name, folder in folders:
            target = self.memory_dir / folder
            if not target.is_dir():
                continue
            for md in sorted(target.glob("*.md")):
                if md.name.casefold() == "index.md":
                    continue
                node = _parse_note(md, self.memory_dir, k_name)
                if node is not None:
                    nodes.append(node)
        return nodes

    def search(
        self,
        *,
        query: str = "",
        kind: str | None = None,
        active_files: list[str] | None = None,
    ) -> list[MemoryNode]:
        q = query.strip().lower()
        results: list[MemoryNode] = []
        for node in self.list_nodes(kind=kind):
            if active_files and node.path_globs:
                matched = any(
                    fnmatch.fnmatch(f.replace("\\", "/"), g.replace("\\", "/"))
                    for f in active_files
                    for g in node.path_globs
                )
                if not matched:
                    continue
            if q:
                haystack = " ".join([node.title, node.summary, node.body, *node.tags]).lower()
                if q not in haystack:
                    continue
            results.append(node)
        return results

    def read(self, node_id: str) -> MemoryNode | None:
        for node in self.list_nodes():
            if node.id == node_id or Path(node.rel_path).stem == node_id:
                return node
        return None

    def save(
        self,
        *,
        title: str,
        summary: str,
        body: str,
        kind: str = "convention",
        tags: list[str] | None = None,
        path_globs: list[str] | None = None,
        node_id: str | None = None,
    ) -> MemoryNode:
        norm_kind = kind if kind in MEMORY_KINDS else "convention"
        folder = KIND_FOLDERS[norm_kind]
        out_dir = self.memory_dir / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        resolved_id = node_id or f"mem-{norm_kind}-{_slug(title)}"
        out_file = out_dir / f"{resolved_id}.md"
        frontmatter = {
            "okf_version": "0.2",
            "id": resolved_id,
            "kind": norm_kind,
            "title": title,
            "summary": summary,
            "tags": list(tags or []),
            "path_globs": list(path_globs or []),
        }
        yaml_text = yaml.safe_dump(frontmatter, sort_keys=False).strip()
        out_file.write_text(f"---\n{yaml_text}\n---\n\n{body.strip()}\n", encoding="utf-8")
        return MemoryNode(
            id=resolved_id,
            kind=norm_kind,
            title=title,
            summary=summary,
            body=body.strip(),
            tags=list(tags or []),
            path_globs=list(path_globs or []),
            rel_path=out_file.relative_to(self.memory_dir).as_posix(),
        )
