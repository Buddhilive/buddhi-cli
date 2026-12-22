"""Read-only projector syncing ``tree-graph.db`` and harness capabilities into ``core.db``."""

from __future__ import annotations

import datetime
import json
import sqlite3
import urllib.parse
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from buddhi.core.errors import GraphSyncError
from buddhi.persist.sqlite_writer import get_db_capabilities

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase

_CODE_NODE_MAP = {
    "file": "file",
    "class": "code_symbol",
    "function": "code_symbol",
    "method": "code_symbol",
    "module": "code_symbol",
}

_EDGE_RELATION_MAP = {
    "calls": "calls",
    "imports": "imports",
    "inherits": "depends_on",
}

_MAX_CAPABILITY_BYTES = 256 * 1024
_MAX_SUMMARY_CHARS = 500
_MAX_CAPABILITY_FILES = 500

_UPSERT_NODE_SQL = """
INSERT INTO graph_nodes (
    id, kind, name, summary, payload_json, owner_node_id, reliability_score, version, updated_at
)
VALUES (?, ?, ?, ?, ?, ?, 1.0, 1, ?)
ON CONFLICT(id) DO UPDATE SET
    kind = excluded.kind,
    name = excluded.name,
    summary = excluded.summary,
    payload_json = excluded.payload_json,
    owner_node_id = excluded.owner_node_id,
    version = CASE
        WHEN graph_nodes.kind IS NOT excluded.kind
          OR graph_nodes.name IS NOT excluded.name
          OR graph_nodes.summary IS NOT excluded.summary
          OR graph_nodes.payload_json IS NOT excluded.payload_json
          OR graph_nodes.owner_node_id IS NOT excluded.owner_node_id
        THEN graph_nodes.version + 1
        ELSE graph_nodes.version
    END,
    updated_at = excluded.updated_at
"""


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _truncate_summary(text: str, limit: int = _MAX_SUMMARY_CHARS) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


@dataclass
class SyncStats:
    """Summary counters produced by a graph or capability sync run."""

    files_synced: int = 0
    symbols_synced: int = 0
    edges_upserted: int = 0
    edges_invalidated: int = 0
    skills_synced: int = 0
    agents_synced: int = 0
    workflows_synced: int = 0
    rules_synced: int = 0
    tools_synced: int = 0
    skipped_reason: str | None = None


def _parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    try:
        loaded = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return {}, parts[2].strip()
    meta = loaded if isinstance(loaded, dict) else {}
    return meta, parts[2].strip()


def _read_safe_markdown(path: Path, allowed_root: Path) -> str | None:
    try:
        resolved = path.resolve(strict=True)
        root_resolved = allowed_root.resolve(strict=True)
        if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
            return None
        if resolved.stat().st_size > _MAX_CAPABILITY_BYTES:
            return None
        return resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _introspect_mcp_tools() -> list[dict[str, Any]]:
    try:
        from buddhi.mcp.server import mcp
    except ImportError:
        return []

    tools: list[dict[str, Any]] = []
    tool_manager = getattr(mcp, "_tool_manager", None)
    raw_tools = getattr(tool_manager, "_tools", None)
    if isinstance(raw_tools, dict):
        for tool in raw_tools.values():
            name = getattr(tool, "name", "")
            if not name:
                continue
            description = str(getattr(tool, "description", "") or "")
            parameters = getattr(tool, "parameters", None) or {}
            tools.append(
                {
                    "name": name,
                    "description": description,
                    "inputSchema": parameters,
                }
            )
    return tools


def sync_capabilities_to_core(
    workspace_root: Path,
    db: CoreDatabase,
    *,
    mcp_tools: Sequence[dict[str, Any]] | None = None,
) -> SyncStats:
    """Index ``.agents/skills/``, ``.agents/agents/``, and MCP tools into ``core.db``."""
    root = workspace_root.resolve()
    now = _utc_now_iso()
    stats = SyncStats()
    rows: list[tuple[str, str, str, str, str, str | None, str]] = []

    skills_root = root / ".agents" / "skills"
    if skills_root.is_dir():
        count = 0
        for skill_md in sorted(skills_root.glob("*/SKILL.md")):
            if count >= _MAX_CAPABILITY_FILES:
                break
            text = _read_safe_markdown(skill_md, skills_root)
            if text is None:
                continue
            meta, body = _parse_frontmatter(text)
            name = str(meta.get("name") or skill_md.parent.name).strip()
            if not name:
                continue
            desc = str(
                meta.get("description") or (body.splitlines()[0] if body else "")
            )
            payload = json.dumps(
                {
                    "name": name,
                    "description": desc,
                    "path": skill_md.relative_to(root).as_posix(),
                    "content": text,
                },
                ensure_ascii=False,
            )
            rows.append(
                (
                    f"skill:{name}",
                    "skill",
                    name,
                    _truncate_summary(desc),
                    payload,
                    None,
                    now,
                )
            )
            stats.skills_synced += 1
            count += 1

    agents_root = root / ".agents" / "agents"
    if agents_root.is_dir():
        count = 0
        for agent_md in sorted(agents_root.glob("*.md")):
            if count >= _MAX_CAPABILITY_FILES:
                break
            text = _read_safe_markdown(agent_md, agents_root)
            if text is None:
                continue
            meta, body = _parse_frontmatter(text)
            name = str(meta.get("name") or agent_md.stem).strip()
            if not name:
                continue
            desc = str(
                meta.get("description") or (body.splitlines()[0] if body else "")
            )
            payload = json.dumps(
                {
                    "name": name,
                    "description": desc,
                    "path": agent_md.relative_to(root).as_posix(),
                    "content": text,
                },
                ensure_ascii=False,
            )
            rows.append(
                (
                    f"agent:{name}",
                    "agent",
                    name,
                    _truncate_summary(desc),
                    payload,
                    None,
                    now,
                )
            )
            stats.agents_synced += 1
            count += 1

    workflows_root = root / ".agents" / "workflows"
    if workflows_root.is_dir():
        count = 0
        for workflow_md in sorted(workflows_root.glob("*.md")):
            if count >= _MAX_CAPABILITY_FILES:
                break
            text = _read_safe_markdown(workflow_md, workflows_root)
            if text is None:
                continue
            meta, body = _parse_frontmatter(text)
            name = str(meta.get("name") or workflow_md.stem).strip()
            if not name:
                continue
            desc = str(
                meta.get("description") or (body.splitlines()[0] if body else "")
            )
            payload = json.dumps(
                {
                    "name": name,
                    "description": desc,
                    "path": workflow_md.relative_to(root).as_posix(),
                    "content": text,
                },
                ensure_ascii=False,
            )
            rows.append(
                (
                    f"workflow:{name}",
                    "workflow",
                    name,
                    _truncate_summary(desc),
                    payload,
                    None,
                    now,
                )
            )
            stats.workflows_synced += 1
            count += 1

    rules_root = root / ".agents" / "rules"
    if rules_root.is_dir():
        count = 0
        for rule_md in sorted(rules_root.glob("*.md")):
            if count >= _MAX_CAPABILITY_FILES:
                break
            text = _read_safe_markdown(rule_md, rules_root)
            if text is None:
                continue
            meta, body = _parse_frontmatter(text)
            name = str(meta.get("name") or rule_md.stem).strip()
            if not name:
                continue
            desc = str(
                meta.get("description") or (body.splitlines()[0] if body else "")
            )
            payload = json.dumps(
                {
                    "name": name,
                    "description": desc,
                    "path": rule_md.relative_to(root).as_posix(),
                    "content": text,
                },
                ensure_ascii=False,
            )
            rows.append(
                (
                    f"rule:{name}",
                    "rule",
                    name,
                    _truncate_summary(desc),
                    payload,
                    None,
                    now,
                )
            )
            stats.rules_synced += 1
            count += 1

    tool_defs = list(mcp_tools) if mcp_tools is not None else _introspect_mcp_tools()
    for tool in tool_defs:
        name = str(tool.get("name") or "").strip()
        if not name:
            continue
        desc = str(tool.get("description") or "")
        payload = json.dumps(tool, ensure_ascii=False)
        rows.append(
            (f"tool:{name}", "tool", name, _truncate_summary(desc), payload, None, now)
        )
        stats.tools_synced += 1

    if rows:
        with db.transaction() as conn:
            conn.executemany(_UPSERT_NODE_SQL, rows)

    return stats


def _read_tree_graph_snapshot(
    workspace_root: Path,
) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    root = workspace_root.resolve()
    graph_db_path = root / ".buddhi" / "graphs" / "tree-graph.db"
    if not graph_db_path.is_file():
        raise GraphSyncError(f"Code graph database not found: {graph_db_path}")

    resolved_db = graph_db_path.resolve(strict=True)
    if not resolved_db.is_relative_to(root):
        raise GraphSyncError(
            f"Refusing to read tree-graph.db outside workspace: {resolved_db}"
        )

    quoted = urllib.parse.quote(resolved_db.as_posix(), safe="/:")
    uri = f"file:{quoted}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as src_conn:
            src_conn.row_factory = sqlite3.Row
            src_conn.execute("PRAGMA query_only = ON")
            caps = get_db_capabilities(src_conn)
            node_rows = src_conn.execute(
                "SELECT id, kind, name, qualified_name, file_path, language, "
                "start_line, end_line, parent_id, signature, external, snippet, community_id "
                "FROM nodes WHERE external = 0"
            ).fetchall()
            if caps["has_edge_confidence"]:
                edge_rows = src_conn.execute(
                    "SELECT source_id, target_id, kind, confidence_score FROM edges"
                ).fetchall()
            else:
                edge_rows = src_conn.execute(
                    "SELECT source_id, target_id, kind, 1.0 AS confidence_score FROM edges"
                ).fetchall()
            return node_rows, edge_rows
    except sqlite3.Error as exc:
        raise GraphSyncError(f"Failed reading {graph_db_path}: {exc}") from exc


def sync_code_graph_to_core(
    workspace_root: Path,
    db: CoreDatabase | None = None,
    *,
    include_capabilities: bool = True,
    temporal_history: bool = True,
    mcp_tools: Sequence[dict[str, Any]] | None = None,
) -> SyncStats:
    """Project ``tree-graph.db`` (read-only) and optional capabilities into ``core.db``."""
    root = workspace_root.resolve()
    node_rows, edge_rows = _read_tree_graph_snapshot(root)

    owns_db = False
    if db is None:
        from buddhi.core.db import CoreDatabase

        db = CoreDatabase(root)
        owns_db = True

    try:
        now = _utc_now_iso()
        stats = SyncStats()
        projected_ids: set[str] = set()
        raw_projected: list[sqlite3.Row] = []
        for row in node_rows:
            orig_kind = str(row["kind"])
            if orig_kind not in _CODE_NODE_MAP:
                continue
            projected_ids.add(str(row["id"]))
            raw_projected.append(row)

        node_upserts: list[tuple[str, str, str, str, str, str | None, str]] = []
        owner_updates: list[tuple[str | None, str]] = []

        for row in raw_projected:
            nid = str(row["id"])
            orig_kind = str(row["kind"])
            mapped_kind = _CODE_NODE_MAP[orig_kind]
            if mapped_kind == "file":
                stats.files_synced += 1
            else:
                stats.symbols_synced += 1

            name = str(row["name"])
            qname = str(row["qualified_name"] or name)
            file_path = row["file_path"]
            start_line = row["start_line"]
            end_line = row["end_line"]
            signature = row["signature"] or ""
            loc = ""
            if file_path:
                if start_line is not None and end_line is not None:
                    loc = f" ({file_path}:{start_line}-{end_line})"
                elif start_line is not None:
                    loc = f" ({file_path}:{start_line})"
                else:
                    loc = f" ({file_path})"
            summary_base = f"{orig_kind} {qname}{loc}"
            if signature:
                summary_base = f"{summary_base} | {signature}"
            summary = _truncate_summary(summary_base)

            payload = json.dumps(
                {
                    "orig_kind": orig_kind,
                    "qualified_name": qname,
                    "file_path": file_path,
                    "language": row["language"],
                    "start_line": start_line,
                    "end_line": end_line,
                    "signature": signature or None,
                    "snippet": row["snippet"],
                    "community_id": row["community_id"],
                },
                ensure_ascii=False,
            )

            parent_id = row["parent_id"]
            valid_owner = (
                str(parent_id)
                if parent_id is not None and str(parent_id) in projected_ids
                else None
            )
            # First pass inserts with NULL owner_node_id to satisfy self-FK regardless of row order.
            node_upserts.append((nid, mapped_kind, name, summary, payload, None, now))
            owner_updates.append((valid_owner, nid))

        incoming_edges: dict[tuple[str, str, str], float] = {}
        for erow in edge_rows:
            rel = _EDGE_RELATION_MAP.get(str(erow["kind"]))
            if rel is None:
                continue
            src = str(erow["source_id"])
            tgt = str(erow["target_id"])
            if src not in projected_ids or tgt not in projected_ids:
                continue
            weight = float(
                erow["confidence_score"]
                if erow["confidence_score"] is not None
                else 1.0
            )
            key = (src, tgt, rel)
            if key not in incoming_edges or weight > incoming_edges[key]:
                incoming_edges[key] = weight

        with db.transaction() as conn:
            if node_upserts:
                # Two-pass owner assignment avoids FK errors when child rows precede parent rows.
                conn.executemany(
                    """
                    INSERT INTO graph_nodes (
                        id, kind, name, summary, payload_json, owner_node_id,
                        reliability_score, version, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 1.0, 1, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        kind = excluded.kind,
                        name = excluded.name,
                        summary = excluded.summary,
                        payload_json = excluded.payload_json,
                        version = CASE
                            WHEN graph_nodes.kind IS NOT excluded.kind
                              OR graph_nodes.name IS NOT excluded.name
                              OR graph_nodes.summary IS NOT excluded.summary
                              OR graph_nodes.payload_json IS NOT excluded.payload_json
                            THEN graph_nodes.version + 1
                            ELSE graph_nodes.version
                        END,
                        updated_at = excluded.updated_at
                    """,
                    node_upserts,
                )
                conn.executemany(
                    """
                    UPDATE graph_nodes
                    SET owner_node_id = ?
                    WHERE id = ? AND owner_node_id IS NOT ?
                    """,
                    [(owner, nid, owner) for owner, nid in owner_updates],
                )

            existing_active = {
                (str(r[0]), str(r[1]), str(r[2]))
                for r in conn.execute(
                    "SELECT source_id, target_id, relation FROM graph_edges "
                    "WHERE relation IN ('calls', 'imports', 'depends_on') AND is_valid = 1"
                ).fetchall()
            }

            if incoming_edges:
                conn.executemany(
                    """
                    INSERT INTO graph_edges (source_id, target_id, relation, weight, is_valid)
                    VALUES (?, ?, ?, ?, 1)
                    ON CONFLICT(source_id, target_id, relation) DO UPDATE SET
                        weight = excluded.weight,
                        is_valid = 1
                    """,
                    [
                        (src, tgt, rel, w)
                        for (src, tgt, rel), w in incoming_edges.items()
                    ],
                )
                stats.edges_upserted = len(incoming_edges)

            removed_edges = existing_active - set(incoming_edges.keys())
            if removed_edges:
                if temporal_history:
                    conn.executemany(
                        "UPDATE graph_edges SET is_valid = 0 "
                        "WHERE source_id = ? AND target_id = ? AND relation = ?",
                        list(removed_edges),
                    )
                else:
                    conn.executemany(
                        "DELETE FROM graph_edges "
                        "WHERE source_id = ? AND target_id = ? AND relation = ?",
                        list(removed_edges),
                    )
                stats.edges_invalidated = len(removed_edges)

        if include_capabilities:
            cap_stats = sync_capabilities_to_core(root, db, mcp_tools=mcp_tools)
            stats.skills_synced = cap_stats.skills_synced
            stats.agents_synced = cap_stats.agents_synced
            stats.workflows_synced = cap_stats.workflows_synced
            stats.rules_synced = cap_stats.rules_synced
            stats.tools_synced = cap_stats.tools_synced

        return stats
    finally:
        if owns_db:
            db.close()


def sync_single_artifact_to_core(
    workspace_root: Path,
    db: CoreDatabase,
    kind: str,
    name: str,
    artifact_path: Path,
    *,
    description: str | None = None,
) -> str:
    """Atomically upsert a single Antigravity artifact node and its embedding into ``core.db``."""
    if kind not in {"skill", "workflow", "rule", "agent"}:
        raise ValueError(f"Unsupported artifact kind: {kind!r}")

    root = workspace_root.resolve()
    allowed_root = root / ".agents"
    text = _read_safe_markdown(artifact_path, allowed_root)
    if text is None:
        raise GraphSyncError(f"Unable to read artifact safely: {artifact_path}")

    meta, body = _parse_frontmatter(text)
    desc = (
        description
        if description is not None and description.strip()
        else str(meta.get("description") or (body.splitlines()[0] if body else ""))
    )
    node_id = f"{kind}:{name}"
    now = _utc_now_iso()
    payload = json.dumps(
        {
            "name": name,
            "description": desc,
            "path": artifact_path.resolve().relative_to(root).as_posix(),
            "content": text,
        },
        ensure_ascii=False,
    )
    summary = _truncate_summary(desc)

    with db.transaction() as conn:
        conn.execute(
            _UPSERT_NODE_SQL,
            (node_id, kind, name, summary, payload, None, now),
        )

    from buddhi.core.embeddings import create_embedding_provider
    from buddhi.core.tool_attention import ToolVectorStore

    provider = create_embedding_provider(dimension=db.embedding_dim)
    store = ToolVectorStore(db, provider)
    store.upsert_node_embedding(node_id, f"{kind} {name} {desc}")
    return node_id


def remove_artifact_from_core(db: CoreDatabase, kind: str, name: str) -> str:
    """Atomically delete an Antigravity artifact node and its embedding from ``core.db``."""
    if kind not in {"skill", "workflow", "rule", "agent"}:
        raise ValueError(f"Unsupported artifact kind: {kind!r}")
    node_id = f"{kind}:{name}"
    with db.transaction() as conn:
        conn.execute("DELETE FROM node_embeddings WHERE node_id = ?", (node_id,))
        conn.execute("DELETE FROM graph_nodes WHERE id = ?", (node_id,))
    return node_id


def maybe_sync_core_db(workspace_root: Path) -> SyncStats | None:
    """Conditionally sync ``tree-graph.db`` into ``core.db`` only if ``core.db`` exists.

    Checks for ``.buddhi/core.db`` before importing ``CoreDatabase`` or ``sqlite_vec``
    so v1.1.0 workspaces without 2.0 core initialized incur zero dependency cost.
    """
    core_db_path = workspace_root.resolve() / ".buddhi" / "core.db"
    if not core_db_path.is_file():
        return None
    return sync_code_graph_to_core(workspace_root, include_capabilities=True)
