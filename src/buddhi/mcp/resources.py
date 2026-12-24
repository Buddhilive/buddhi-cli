"""Dynamic database-backed MCP Resources (`buddhi://`)."""

from __future__ import annotations

import json
from typing import Any

import yaml

from buddhi.capabilities.session import SessionTracker
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.paths import repo_scope_for, resolve_repo_root
from buddhi.core.security import (
    ValidationError,
    decode_uri_segment,
    validate_capability_name,
    validate_capability_type,
    validate_resource_path,
)


def render_capability_index(store: CapabilityStore, repo_root: str) -> str:
    """Render compact JSON index of visible capabilities and phase entrypoints."""
    scope = repo_scope_for(resolve_repo_root(repo_root))
    nodes = store.list_effective(repo_scope=scope, include_body=False)
    items = [
        {
            "id": n.id,
            "type": n.type,
            "name": n.name,
            "scope": n.scope,
            "title": n.title,
            "summary": n.summary,
            "est_tokens": n.estimated_tokens,
        }
        for n in nodes
    ]
    present = {n.id for n in nodes}
    phase_map = {
        "plan": ["global:workflow:plan-support"],
        "grill": ["global:workflow:grill-me-support"],
        "build": ["global:skill:debug", "global:skill:refactor-clean"],
        "verify": ["global:skill:verify", "global:skill:write-tests"],
        "review": ["global:skill:review", "global:skill:code-review"],
    }
    phase_entrypoints = {
        phase: [cid for cid in ids if cid in present] for phase, ids in phase_map.items()
    }
    return json.dumps(
        {
            "repo_scope": scope,
            "count": len(items),
            "phase_entrypoints": phase_entrypoints,
            "capabilities": items,
        },
        indent=2,
    )


def render_capability_markdown(
    store: CapabilityStore,
    raw_type: str,
    raw_name: str,
    repo_root: str,
) -> str:
    """Render a capability as Markdown with synthesized YAML frontmatter from SQLite."""
    cap_type = validate_capability_type(decode_uri_segment(raw_type))
    name = validate_capability_name(decode_uri_segment(raw_name))
    scope = repo_scope_for(resolve_repo_root(repo_root))
    node = store.resolve_by_type_name(cap_type, name, repo_scope=scope)
    if node is None:
        raise ValidationError("not_found", f"Capability {cap_type}/{name} not found.")
    edges = store.get_outgoing_edges([node.id])
    resources = store.list_resources(node.id, include_body=False)
    fm: dict[str, Any] = {
        "id": node.id,
        "type": node.type,
        "name": node.name,
        "scope": node.scope,
        "title": node.title,
        "summary": node.summary,
        "version": node.version,
        "origin": node.origin,
        "preconditions": node.preconditions.to_dict(),
        "edges": [{"target": e.target_id, "relation": e.relation} for e in edges],
        "resources": [r.rel_path for r in resources],
    }
    yaml_text = yaml.safe_dump(fm, sort_keys=False).strip()
    return f"---\n{yaml_text}\n---\n\n{node.body}\n"


def render_capability_resource(
    store: CapabilityStore,
    raw_type: str,
    raw_name: str,
    raw_rel_path: str,
    repo_root: str,
) -> str:
    """Fetch an embedded CapabilityResource body directly from SQLite."""
    cap_type = validate_capability_type(decode_uri_segment(raw_type))
    name = validate_capability_name(decode_uri_segment(raw_name))
    rel_path = validate_resource_path(raw_rel_path)
    scope = repo_scope_for(resolve_repo_root(repo_root))
    node = store.resolve_by_type_name(cap_type, name, repo_scope=scope)
    if node is None:
        raise ValidationError("not_found", f"Capability {cap_type}/{name} not found.")
    res = store.get_resource(node.id, rel_path)
    if res is None:
        raise ValidationError("not_found", f"Resource {rel_path!r} not found on {node.id}.")
    return res.body.decode("utf-8", errors="replace")


def render_current_state(tracker: SessionTracker, repo_root: str) -> str:
    """Render active ExecutionState JSON snapshot."""
    from buddhi.core.paths import compute_repo_id

    state = tracker.get(repo_id=compute_repo_id(repo_root))
    return json.dumps(state.to_dict(), indent=2)
