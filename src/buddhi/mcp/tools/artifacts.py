"""Deterministic Antigravity artifact authoring MCP tool (``buddhi_manage_artifact``)."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import yaml

from buddhi.core.errors import CoreError, SqliteVecNotInstalledError
from buddhi.memory.security import SECRET_PATTERNS, WINDOWS_RESERVED

ALLOWED_ARTIFACT_KINDS = frozenset({"skill", "workflow", "rule", "agent"})
ALLOWED_ARTIFACT_ACTIONS = frozenset({"add", "update", "remove", "list"})
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_MAX_ARTIFACT_BYTES = 256 * 1024


def _validate_slug(name: str) -> str:
    slug = name.strip()
    if not slug or not _SLUG_RE.match(slug):
        raise ValueError(
            f"Invalid artifact name {name!r}; expected lowercase slug matching ^[a-z0-9][a-z0-9_-]{{0,63}}$."
        )
    if slug.lower() in WINDOWS_RESERVED:
        raise ValueError(f"Reserved Windows device name is forbidden: {name!r}")
    return slug


def _kind_root(workspace_root: Path, kind: str) -> Path:
    mapping = {
        "skill": "skills",
        "workflow": "workflows",
        "rule": "rules",
        "agent": "agents",
    }
    if kind not in mapping:
        raise ValueError(
            f"Invalid artifact kind {kind!r}; expected one of: skill, workflow, rule, agent."
        )
    return workspace_root / ".agents" / mapping[kind]


def _resolve_artifact_path(workspace_root: Path, kind: str, name: str) -> Path:
    slug = _validate_slug(name)
    root = workspace_root.resolve()
    agents_dir = root / ".agents"
    kind_dir = _kind_root(root, kind)

    rel_parts: tuple[str, ...]
    if kind == "skill":
        candidate = kind_dir / slug / "SKILL.md"
        rel_parts = (".agents", "skills", slug, "SKILL.md")
    else:
        candidate = kind_dir / f"{slug}.md"
        rel_parts = (".agents", kind_dir.name, f"{slug}.md")

    cursor = root
    for part in rel_parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"Symlink path components are forbidden: {cursor}")

    resolved = candidate.resolve(strict=False)
    allowed_base = agents_dir.resolve(strict=False)
    if not resolved.is_relative_to(allowed_base):
        raise ValueError(f"Artifact path escapes .agents/: {resolved}")
    return resolved


def _check_content_safety(content: str) -> None:
    encoded = content.encode("utf-8")
    if len(encoded) > _MAX_ARTIFACT_BYTES:
        raise ValueError(f"Artifact content exceeds {_MAX_ARTIFACT_BYTES} byte limit.")
    for pattern in SECRET_PATTERNS:
        if pattern.search(content):
            raise ValueError(
                "Artifact content rejected because it appears to contain a secret or credential."
            )


def _parse_and_validate_frontmatter(
    content: str, *, kind: str, slug: str, description: str | None
) -> tuple[str, str]:
    """Validate YAML frontmatter with ``yaml.safe_load`` and normalize description."""
    stripped = content.lstrip("\ufeff")
    if not stripped.startswith("---"):
        desc = (description or f"Antigravity {kind} {slug}.").strip()
        if kind in ("skill", "agent"):
            header = f"---\nname: {slug}\ndescription: {json.dumps(desc)}\n---\n\n"
            return header + stripped, desc
        return stripped, desc

    parts = stripped.split("---", 2)
    if len(parts) < 3:
        raise ValueError("Malformed YAML frontmatter: missing closing '---'.")
    try:
        loaded = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML frontmatter: {exc}") from exc
    if loaded is not None and not isinstance(loaded, dict):
        raise ValueError("YAML frontmatter must be a mapping object.")
    meta: dict[str, Any] = loaded if isinstance(loaded, dict) else {}
    body = parts[2].strip()
    resolved_desc = (
        description.strip()
        if description and description.strip()
        else str(
            meta.get("description") or (body.splitlines()[0] if body else "")
        ).strip()
    )
    return stripped, resolved_desc


def _atomic_write_utf8(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    had_original = target.exists()
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".artifact-tmp-")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        if had_original:
            try:
                shutil.copymode(target, tmp_path)
            except OSError:
                pass
        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _list_artifacts(workspace_root: Path, kind: str) -> list[dict[str, str]]:
    kind_dir = _kind_root(workspace_root.resolve(), kind)
    if not kind_dir.is_dir():
        return []
    items: list[dict[str, str]] = []
    if kind == "skill":
        for skill_md in sorted(kind_dir.glob("*/SKILL.md")):
            if skill_md.is_symlink() or skill_md.parent.is_symlink():
                continue
            items.append(
                {
                    "name": skill_md.parent.name,
                    "kind": kind,
                    "path": skill_md.relative_to(workspace_root.resolve()).as_posix(),
                }
            )
    else:
        for md in sorted(kind_dir.glob("*.md")):
            if md.is_symlink():
                continue
            items.append(
                {
                    "name": md.stem,
                    "kind": kind,
                    "path": md.relative_to(workspace_root.resolve()).as_posix(),
                }
            )
    return items


def _sync_core_best_effort(
    workspace_root: Path,
    *,
    kind: str,
    name: str,
    artifact_path: Path | None,
    description: str | None,
    remove: bool,
) -> tuple[bool, str | None]:
    """Sync mutation to ``core.db`` and invalidate cached ``LazySchemaLoader``."""
    from buddhi.mcp.tools.attention import clear_schema_loader_cache

    clear_schema_loader_cache(workspace_root)
    try:
        from buddhi.core.db import CoreDatabase
        from buddhi.core.graph_sync import (
            remove_artifact_from_core,
            sync_single_artifact_to_core,
        )

        with CoreDatabase(workspace_root, embedding_dim=768) as db:
            if remove:
                node_id = remove_artifact_from_core(db, kind, name)
            else:
                assert artifact_path is not None
                node_id = sync_single_artifact_to_core(
                    workspace_root,
                    db,
                    kind,
                    name,
                    artifact_path,
                    description=description,
                )
        return True, node_id
    except (SqliteVecNotInstalledError, ImportError):
        return False, None
    except (CoreError, ValueError, OSError):
        return False, None


def execute_manage_artifact(
    kind: str,
    action: str,
    *,
    name: str | None = None,
    content: str | None = None,
    description: str | None = None,
    root_path: Path | None = None,
) -> str:
    """Deterministically add, update, remove, or list Antigravity artifacts."""
    ws_root = (root_path or Path.cwd()).resolve()
    norm_kind = kind.strip().lower()
    norm_action = action.strip().lower()

    if norm_kind not in ALLOWED_ARTIFACT_KINDS:
        return json.dumps(
            {
                "status": "error",
                "error": f"Invalid kind {kind!r}; expected one of: agent, rule, skill, workflow.",
            }
        )
    if norm_action not in ALLOWED_ARTIFACT_ACTIONS:
        return json.dumps(
            {
                "status": "error",
                "error": f"Invalid action {action!r}; expected one of: add, list, remove, update.",
            }
        )

    if norm_action == "list":
        return json.dumps(
            {
                "status": "ok",
                "action": "list",
                "kind": norm_kind,
                "items": _list_artifacts(ws_root, norm_kind),
            },
            ensure_ascii=False,
        )

    if not name or not name.strip():
        return json.dumps(
            {
                "status": "error",
                "error": f"Parameter 'name' is required for action '{norm_action}'.",
            }
        )

    try:
        slug = _validate_slug(name)
        target = _resolve_artifact_path(ws_root, norm_kind, slug)
    except ValueError as exc:
        return json.dumps({"status": "error", "error": str(exc)})

    rel_path = target.relative_to(ws_root).as_posix()

    if norm_action == "remove":
        if not target.exists():
            return json.dumps(
                {
                    "status": "error",
                    "error": f"Artifact not found: {rel_path}",
                }
            )
        target.unlink()
        if norm_kind == "skill":
            skill_dir = target.parent
            try:
                if skill_dir.is_dir() and not any(skill_dir.iterdir()):
                    skill_dir.rmdir()
            except OSError:
                pass
        synced, node_id = _sync_core_best_effort(
            ws_root,
            kind=norm_kind,
            name=slug,
            artifact_path=None,
            description=None,
            remove=True,
        )
        return json.dumps(
            {
                "status": "ok",
                "action": "remove",
                "kind": norm_kind,
                "name": slug,
                "path": rel_path,
                "core_synced": synced,
                "node_id": node_id,
            },
            ensure_ascii=False,
        )

    # add or update
    if content is None or not content.strip():
        return json.dumps(
            {
                "status": "error",
                "error": f"Parameter 'content' is required for action '{norm_action}'.",
            }
        )

    if norm_action == "add" and target.exists():
        return json.dumps(
            {
                "status": "error",
                "error": f"Artifact already exists: {rel_path}. Use action='update' to modify it.",
            }
        )
    if norm_action == "update" and not target.exists():
        return json.dumps(
            {
                "status": "error",
                "error": f"Artifact does not exist: {rel_path}. Use action='add' to create it.",
            }
        )

    try:
        _check_content_safety(content)
        normalized, resolved_desc = _parse_and_validate_frontmatter(
            content, kind=norm_kind, slug=slug, description=description
        )
        _atomic_write_utf8(target, normalized)
    except (ValueError, OSError) as exc:
        return json.dumps({"status": "error", "error": str(exc)})

    synced, node_id = _sync_core_best_effort(
        ws_root,
        kind=norm_kind,
        name=slug,
        artifact_path=target,
        description=resolved_desc,
        remove=False,
    )
    return json.dumps(
        {
            "status": "ok",
            "action": norm_action,
            "kind": norm_kind,
            "name": slug,
            "path": rel_path,
            "core_synced": synced,
            "node_id": node_id,
        },
        ensure_ascii=False,
    )
