"""Lightweight non-code extractors for Dockerfile, SQL, YAML, and Markdown."""

from __future__ import annotations

import re

from buddhi.codegraph.models import (
    ExtractedEdge,
    ExtractedNode,
    FileExtract,
    RawReference,
)

_SQL_TABLE_RE = re.compile(
    r"^\s*CREATE\s+(?:TEMP(?:ORARY)?\s+)?(?:TABLE|VIEW)\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"']?([A-Za-z_][A-Za-z0-9_.]*)[`\"']?",
    re.IGNORECASE | re.MULTILINE,
)
_MD_HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$", re.MULTILINE)
_FILE_REF_RE = re.compile(
    r"(?:`|\(|\"|')([A-Za-z0-9_./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|sql|yaml|yml|md|json|toml))(?::\d+)?(?:`|\)|\"|')"
)
_DOCKER_FROM_RE = re.compile(r"^\s*FROM\s+([^\s]+)(?:\s+AS\s+([A-Za-z0-9_-]+))?", re.IGNORECASE | re.MULTILINE)
_DOCKER_COPY_RE = re.compile(r"^\s*(?:COPY|ADD)\s+(?:--[^\s]+\s+)*([^\s]+)", re.IGNORECASE | re.MULTILINE)
_YAML_SERVICE_RE = re.compile(r"^  ([A-Za-z][A-Za-z0-9_-]*):\s*$", re.MULTILINE)
_YAML_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*", re.MULTILINE)


def extract_noncode(
    source: str,
    file_id: str,
    rel_path: str,
    language: str,
    lines: list[str],
    result: FileExtract,
) -> bool:
    """Populate FileExtract for dockerfile/sql/yaml/markdown. Returns True if handled."""
    if language == "sql":
        _extract_sql(source, file_id, rel_path, lines, result)
        return True
    if language == "markdown":
        _extract_markdown(source, file_id, rel_path, lines, result)
        return True
    if language == "dockerfile":
        _extract_dockerfile(source, file_id, rel_path, lines, result)
        return True
    if language == "yaml":
        _extract_yaml(source, file_id, rel_path, lines, result)
        return True
    return False


def _add_file_refs(source: str, file_id: str, rel_path: str, result: FileExtract) -> None:
    seen: set[str] = set()
    for m in _FILE_REF_RE.finditer(source):
        ref = m.group(1).strip()
        if not ref or ref == rel_path or ref in seen or len(seen) >= 40:
            continue
        seen.add(ref)
        target_id = f"file:{ref.lstrip('./')}"
        result.edges.append(
            ExtractedEdge(
                source_id=file_id,
                target_id=target_id,
                kind="config_ref",
                context="file_ref",
                confidence="INFERRED",
                confidence_score=0.6,
                resolved=False,
            )
        )


def _extract_sql(
    source: str, file_id: str, rel_path: str, lines: list[str], result: FileExtract
) -> None:
    seen: set[str] = set()
    for m in _SQL_TABLE_RE.finditer(source):
        tbl = m.group(1)
        if tbl in seen:
            continue
        seen.add(tbl)
        ln = source.count("\n", 0, m.start()) + 1
        nid = f"table:{rel_path}:{tbl}"
        sig = lines[ln - 1].strip()[:160] if 1 <= ln <= len(lines) else ""
        result.nodes.append(
            ExtractedNode(
                id=nid,
                kind="table",
                name=tbl,
                qualified_name=f"{rel_path}::{tbl}",
                file_path=rel_path,
                language="sql",
                start_line=ln,
                end_line=ln,
                parent_id=file_id,
                signature=sig,
            )
        )
        result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
    _add_file_refs(source, file_id, rel_path, result)


def _extract_markdown(
    source: str, file_id: str, rel_path: str, lines: list[str], result: FileExtract
) -> None:
    seen: set[str] = set()
    for m in _MD_HEADING_RE.finditer(source):
        title = m.group(2).strip()[:80]
        if not title or title in seen or len(seen) >= 30:
            continue
        seen.add(title)
        ln = source.count("\n", 0, m.start()) + 1
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or f"h{ln}"
        nid = f"heading:{rel_path}:{slug}"
        result.nodes.append(
            ExtractedNode(
                id=nid,
                kind="heading",
                name=title,
                qualified_name=f"{rel_path}#{slug}",
                file_path=rel_path,
                language="markdown",
                start_line=ln,
                end_line=ln,
                parent_id=file_id,
                signature=lines[ln - 1].strip()[:160] if 1 <= ln <= len(lines) else "",
            )
        )
        result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
    _add_file_refs(source, file_id, rel_path, result)


def _extract_dockerfile(
    source: str, file_id: str, rel_path: str, lines: list[str], result: FileExtract
) -> None:
    for m in _DOCKER_FROM_RE.finditer(source):
        image = m.group(1)
        stage = m.group(2) or image.split("/")[-1].split(":")[0]
        ln = source.count("\n", 0, m.start()) + 1
        nid = f"service:{rel_path}:{stage}:{ln}"
        result.nodes.append(
            ExtractedNode(
                id=nid,
                kind="service",
                name=stage,
                qualified_name=f"{rel_path}::{stage}",
                file_path=rel_path,
                language="dockerfile",
                start_line=ln,
                end_line=ln,
                parent_id=file_id,
                signature=lines[ln - 1].strip()[:160] if 1 <= ln <= len(lines) else "",
            )
        )
        result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
    for m in _DOCKER_COPY_RE.finditer(source):
        src_ref = m.group(1).strip("./")
        if src_ref and not src_ref.startswith("$"):
            result.edges.append(
                ExtractedEdge(
                    source_id=file_id,
                    target_id=f"file:{src_ref}",
                    kind="config_ref",
                    context="dockerfile_copy",
                    confidence="INFERRED",
                    confidence_score=0.6,
                    resolved=False,
                )
            )
    _add_file_refs(source, file_id, rel_path, result)


def _extract_yaml(
    source: str, file_id: str, rel_path: str, lines: list[str], result: FileExtract
) -> None:
    is_compose = "services:" in source
    if is_compose:
        in_services = False
        for i, line in enumerate(lines, start=1):
            if line.startswith("services:"):
                in_services = True
                continue
            if in_services and line and not line.startswith(" "):
                in_services = False
            if in_services:
                m = re.match(r"^  ([A-Za-z][A-Za-z0-9_-]*):\s*$", line)
                if m:
                    svc = m.group(1)
                    nid = f"service:{rel_path}:{svc}"
                    result.nodes.append(
                        ExtractedNode(
                            id=nid,
                            kind="service",
                            name=svc,
                            qualified_name=f"{rel_path}::{svc}",
                            file_path=rel_path,
                            language="yaml",
                            start_line=i,
                            end_line=i,
                            parent_id=file_id,
                            signature=line.strip()[:160],
                        )
                    )
                    result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
    else:
        seen: set[str] = set()
        for m in _YAML_KEY_RE.finditer(source):
            key = m.group(1)
            if key in seen or len(seen) >= 20:
                continue
            seen.add(key)
            ln = source.count("\n", 0, m.start()) + 1
            nid = f"config:{rel_path}:{key}"
            result.nodes.append(
                ExtractedNode(
                    id=nid,
                    kind="config",
                    name=key,
                    qualified_name=f"{rel_path}::{key}",
                    file_path=rel_path,
                    language="yaml",
                    start_line=ln,
                    end_line=ln,
                    parent_id=file_id,
                    signature=lines[ln - 1].strip()[:160] if 1 <= ln <= len(lines) else "",
                )
            )
            result.edges.append(ExtractedEdge(file_id, nid, "contains", "contains"))
    _ = RawReference
    _add_file_refs(source, file_id, rel_path, result)
