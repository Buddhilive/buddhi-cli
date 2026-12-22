"""Ingestion of `.agents/` assets, `AGENTS.md`, and trusted local stdio MCP servers."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Any

from buddhi.agents_loader.discovery import _walk_workspace_roots, discover_agents_assets
from buddhi.agents_loader.mcp_config import McpServerSpec
from buddhi.capabilities.embeddings import EmbeddingProvider, encode_sparse_vector
from buddhi.capabilities.models import (
    CapabilityEdge,
    CapabilityKind,
    CapabilityNode,
    CapabilityScope,
    GatePolicy,
    SyncReport,
)
from buddhi.capabilities.safety import (
    CapabilitySafetyError,
    is_contained_path,
    read_text_bounded,
    validate_capability_safety,
)
from buddhi.config import get_agents_home
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.runtime.tokenizer import estimate_tokens
from buddhi.storage.capability_repository import (
    CapabilityRepository,
    EmbeddingRecord,
    UpsertItem,
)
from buddhi.storage.repositories import Repositories

_SCOPE_MAP: dict[str, CapabilityScope] = {
    "builtin": "builtin",
    "user": "global",
    "project": "workspace",
}


def compute_version_hash(
    summary_tier1: str,
    payload_tier2: str,
    schema_json: dict[str, Any],
    gate_policy: GatePolicy,
) -> str:
    h = hashlib.sha256()
    h.update(summary_tier1.encode("utf-8"))
    h.update(b"\x00")
    h.update(payload_tier2.encode("utf-8"))
    h.update(b"\x00")
    h.update(json.dumps(schema_json, sort_keys=True).encode("utf-8"))
    h.update(b"\x00")
    h.update(gate_policy.model_dump_json().encode("utf-8"))
    return h.hexdigest()[:24]


def _normalize_workspace_root(workspace: Path) -> str:
    return Path(os.path.realpath(str(workspace))).as_posix()


def _scope_hash(scope: str, workspace_root: str) -> str:
    if scope != "workspace":
        return scope
    return hashlib.sha256(workspace_root.encode("utf-8")).hexdigest()[:8]


def make_node_id(
    kind: CapabilityKind,
    name: str,
    scope: CapabilityScope,
    source: str,
    workspace_root: str,
) -> str:
    sh = _scope_hash(scope, workspace_root)
    return f"{kind}:{sh}:{source}:{name}"


def _parse_str_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [p.strip() for p in value.split(",") if p.strip()]
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _extract_gate_policy(metadata: dict[str, Any], *, is_rule: bool = False) -> GatePolicy:
    phases = _parse_str_list(metadata.get("required_phases") or metadata.get("phase"))
    completed = _parse_str_list(metadata.get("required_completed") or metadata.get("preconditions"))
    globs = _parse_str_list(metadata.get("applies_to_path") or metadata.get("globs"))
    mandatory = bool(metadata.get("mandatory", False))
    requires_approval = bool(metadata.get("requires_approval", False))
    risk_raw = metadata.get("risk_level")
    risk_level = (
        risk_raw
        if risk_raw in {"read_only", "mutating_workspace", "high_risk", "hard_deny"}
        else None
    )
    if is_rule and "mandatory" not in metadata and not globs:
        mandatory = False
    return GatePolicy(
        required_phases=phases,
        required_completed=completed,
        path_globs=globs,
        mandatory=mandatory,
        requires_approval=requires_approval,
        risk_level=risk_level,
    )


def compute_mcp_config_digest(workspace: Path) -> str | None:
    """Compute SHA-256 digest across workspace hierarchy `.agents/mcp_config.json` files."""
    configs: list[Path] = []
    for root in _walk_workspace_roots(workspace):
        mcp_path = root / ".agents" / "mcp_config.json"
        if mcp_path.exists():
            configs.append(mcp_path)
    if not configs:
        return None
    hasher = hashlib.sha256()
    for cfg_path in configs:
        hasher.update(Path(os.path.realpath(str(cfg_path))).as_posix().encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(cfg_path.read_bytes())
        hasher.update(b"\x00")
    return hasher.hexdigest()


class McpTrustGate:
    """SHA-256 trust gate for workspace `.agents/mcp_config.json` (mirrors HookTrustGate)."""

    _KEY_PREFIX = "mcp_config:"

    def __init__(self, repos: Repositories) -> None:
        self.repos = repos

    def is_trusted(self, workspace: Path) -> bool:
        current = compute_mcp_config_digest(workspace)
        if current is None:
            return True
        ws_key = str(workspace.resolve())
        proj = self.repos.upsert_project(ws_key)
        stored = proj.hook_trust_digests.get(f"{self._KEY_PREFIX}{ws_key}")
        if not stored:
            return False
        return hmac.compare_digest(stored, current)

    def approve(self, workspace: Path) -> str | None:
        digest = compute_mcp_config_digest(workspace)
        if digest is None:
            return None
        ws_key = str(workspace.resolve())
        proj = self.repos.upsert_project(ws_key)
        digests = dict(proj.hook_trust_digests)
        digests[f"{self._KEY_PREFIX}{ws_key}"] = digest
        with self.repos.db.write_tx() as conn:
            conn.execute(
                "UPDATE projects SET hook_trust_digests_json = ? WHERE id = ?",
                (json.dumps(digests, sort_keys=True), proj.id),
            )
        return digest


class CapabilityIngestor:
    """Discovers `.agents/` assets and local stdio MCP tools and indexes them into SQLite."""

    def __init__(
        self,
        repo: CapabilityRepository,
        embeddings: EmbeddingProvider,
        workspace: Path,
        mcp_bridge: McpToolBridge | None = None,
        mcp_trust: McpTrustGate | None = None,
    ) -> None:
        self.repo = repo
        self.embeddings = embeddings
        self.workspace = workspace.resolve()
        self.workspace_root = _normalize_workspace_root(self.workspace)
        self.mcp_bridge = mcp_bridge or McpToolBridge(self.workspace)
        self.mcp_trust = mcp_trust

    def _allowed_root_for(self, scope: str, path: Path) -> Path:
        if scope == "project":
            return self.workspace
        if scope == "user":
            return get_agents_home()
        return path.parent.parent.parent

    def _first_line_summary(self, fallback: str, body: str) -> str:
        if fallback.strip():
            return fallback.strip()[:240]
        for line in body.splitlines():
            clean = line.strip().lstrip("#").strip()
            if clean and not clean.startswith("---"):
                return clean[:240]
        return fallback[:240]

    def _build_node(
        self,
        *,
        kind: CapabilityKind,
        name: str,
        scope: CapabilityScope,
        source: str,
        source_uri: str | None,
        summary: str,
        payload: str,
        schema_json: dict[str, Any] | None = None,
        gate_policy: GatePolicy | None = None,
        metadata: dict[str, Any] | None = None,
        status: str = "active",
    ) -> tuple[CapabilityNode, str]:
        schema = schema_json or {}
        policy = gate_policy or GatePolicy()
        ws_root = self.workspace_root if scope == "workspace" else ""
        canonical_key = f"{kind}:{name}"
        nid = make_node_id(kind, name, scope, source, ws_root)
        vhash = compute_version_hash(summary, payload, schema, policy)
        node = CapabilityNode(
            id=nid,
            kind=kind,
            name=name,
            canonical_key=canonical_key,
            scope=scope,
            workspace_root=ws_root,
            source=source,  # type: ignore[arg-type]
            source_uri=source_uri,
            summary_tier1=summary,
            payload_tier2=payload,
            input_schema=schema,
            gate_policy=policy,
            metadata=metadata or {},
            token_cost_tier1=max(1, estimate_tokens(f"{canonical_key}: {summary}")),
            token_cost_tier2=estimate_tokens(payload) + estimate_tokens(json.dumps(schema)),
            version_hash=vhash,
            enabled=True,
            status=status,  # type: ignore[arg-type]
        )
        terms = f"{name} {canonical_key} {summary} {' '.join(policy.path_globs)} {payload[:600]}"
        return node, terms

    async def sync_workspace(
        self,
        *,
        introspect_mcp: bool = True,
        paths: set[Path] | None = None,
        trust_mcp_override: bool = False,
    ) -> SyncReport:
        report = SyncReport()
        assets = discover_agents_assets(self.workspace)
        report.warnings.extend(assets.warnings)

        raw_nodes: list[tuple[CapabilityNode, str, dict[str, Any]]] = []
        active_fs_uris: set[str] = set()
        active_mcp_uris: set[str] = set()

        def path_matches_filter(target: Path) -> bool:
            if paths is None:
                return True
            target_real = Path(os.path.realpath(str(target)))
            return any(target_real == Path(os.path.realpath(str(p))) for p in paths)

        # Skills
        for skill in assets.skills:
            if not path_matches_filter(skill.path):
                continue
            scope = _SCOPE_MAP.get(skill.scope, "workspace")
            root = self._allowed_root_for(skill.scope, skill.path)
            try:
                warns = validate_capability_safety(
                    asset_path=skill.path.parent,
                    asset_root=root,
                )
                report.warnings.extend(warns)
                text = read_text_bounded(skill.path)
                validate_capability_safety(content_text=text)
            except (CapabilitySafetyError, OSError, UnicodeDecodeError) as exc:
                report.warnings.append(f"Rejected skill {skill.path}: {exc}")
                continue
            uri = Path(os.path.realpath(str(skill.path))).as_posix()
            active_fs_uris.add(uri)
            policy = _extract_gate_policy(skill.metadata)
            summary = self._first_line_summary(skill.description, text)
            node, terms = self._build_node(
                kind="skill",
                name=skill.name,
                scope=scope,
                source="filesystem",
                source_uri=uri,
                summary=summary,
                payload=text,
                gate_policy=policy,
                metadata={
                    "mtime_ns": skill.path.stat().st_mtime_ns,
                    "requires_skills": _parse_str_list(skill.metadata.get("requires_skills")),
                    "requires_agents": _parse_str_list(skill.metadata.get("requires_agents")),
                    "depends_on": _parse_str_list(skill.metadata.get("depends_on")),
                },
            )
            raw_nodes.append((node, terms, skill.metadata))

        # Rules
        for rule in assets.rules:
            if not path_matches_filter(rule.path):
                continue
            scope = _SCOPE_MAP.get(rule.scope, "workspace")
            root = self._allowed_root_for(rule.scope, rule.path)
            try:
                warns = validate_capability_safety(asset_path=rule.path, asset_root=root)
                report.warnings.extend(warns)
                validate_capability_safety(content_text=rule.content)
            except (CapabilitySafetyError, OSError) as exc:
                report.warnings.append(f"Rejected rule {rule.path}: {exc}")
                continue
            uri = Path(os.path.realpath(str(rule.path))).as_posix()
            active_fs_uris.add(uri)
            meta = dict(rule.metadata)
            if rule.name == "AGENTS.md":
                meta.setdefault("mandatory", True)
            policy = _extract_gate_policy(meta, is_rule=True)
            summary = self._first_line_summary(str(meta.get("description") or ""), rule.content)
            node, terms = self._build_node(
                kind="rule",
                name=rule.name,
                scope=scope,
                source="filesystem",
                source_uri=uri,
                summary=summary,
                payload=rule.content,
                gate_policy=policy,
                metadata={"mtime_ns": rule.path.stat().st_mtime_ns},
            )
            raw_nodes.append((node, terms, meta))

        # Workflows
        for wf in assets.workflows:
            if not path_matches_filter(wf.path):
                continue
            scope = _SCOPE_MAP.get(wf.scope, "workspace")
            root = self._allowed_root_for(wf.scope, wf.path)
            try:
                warns = validate_capability_safety(asset_path=wf.path, asset_root=root)
                report.warnings.extend(warns)
                validate_capability_safety(content_text=wf.content)
            except (CapabilitySafetyError, OSError) as exc:
                report.warnings.append(f"Rejected workflow {wf.path}: {exc}")
                continue
            uri = Path(os.path.realpath(str(wf.path))).as_posix()
            active_fs_uris.add(uri)
            policy = _extract_gate_policy(wf.metadata)
            summary = self._first_line_summary(wf.description, wf.content)
            node, terms = self._build_node(
                kind="workflow",
                name=wf.name,
                scope=scope,
                source="filesystem",
                source_uri=uri,
                summary=summary,
                payload=wf.content,
                gate_policy=policy,
                metadata={
                    "mtime_ns": wf.path.stat().st_mtime_ns,
                    "requires_skills": _parse_str_list(wf.metadata.get("requires_skills")),
                    "requires_agents": _parse_str_list(wf.metadata.get("requires_agents")),
                    "depends_on": _parse_str_list(wf.metadata.get("depends_on")),
                },
            )
            raw_nodes.append((node, terms, wf.metadata))

        # Agent presets
        for preset in assets.agents:
            if not path_matches_filter(preset.path):
                continue
            scope = _SCOPE_MAP.get(preset.scope, "workspace")
            root = self._allowed_root_for(preset.scope, preset.path)
            try:
                warns = validate_capability_safety(asset_path=preset.path, asset_root=root)
                report.warnings.extend(warns)
                body = read_text_bounded(preset.path)
                validate_capability_safety(content_text=body)
            except (CapabilitySafetyError, OSError, UnicodeDecodeError) as exc:
                report.warnings.append(f"Rejected agent preset {preset.path}: {exc}")
                continue
            uri = Path(os.path.realpath(str(preset.path))).as_posix()
            active_fs_uris.add(uri)
            policy = _extract_gate_policy(preset.metadata)
            summary = self._first_line_summary(preset.description, body)
            node, terms = self._build_node(
                kind="agent_preset",
                name=preset.name,
                scope=scope,
                source="filesystem",
                source_uri=uri,
                summary=summary,
                payload=body,
                gate_policy=policy,
                metadata={
                    "mtime_ns": preset.path.stat().st_mtime_ns,
                    "tools": preset.tools,
                },
            )
            raw_nodes.append((node, terms, preset.metadata))

        # Local stdio MCP servers (only on full sync or when mcp_config.json changed)
        mcp_config_changed = paths is None or any(
            p.name == "mcp_config.json" for p in paths
        )
        pending_mcp_edges: list[tuple[str, str]] = []
        if introspect_mcp and mcp_config_changed:
            project_trusted = (
                True
                if trust_mcp_override
                else (
                    self.mcp_trust.is_trusted(self.workspace)
                    if self.mcp_trust is not None
                    else False
                )
            )
            for server_name, spec in assets.mcp_servers.items():
                scope = _SCOPE_MAP.get(spec.scope, "workspace")
                server_uri = f"mcp://{server_name}"
                active_mcp_uris.add(server_uri)
                if spec.scope == "project" and not project_trusted:
                    report.mcp_servers_unavailable += 1
                    report.warnings.append(
                        f"MCP server {server_name!r} is untrusted; "
                        "run `buddhi mcp trust` to enable."
                    )
                    s_node, s_terms = self._build_node(
                        kind="mcp_server",
                        name=server_name,
                        scope=scope,
                        source="mcp_introspection",
                        source_uri=server_uri,
                        summary=f"Untrusted local stdio MCP server: {server_name}",
                        payload=json.dumps({"command": spec.command, "args": spec.args}),
                        metadata={"diagnostic": "untrusted_mcp_config"},
                        status="unavailable",
                    )
                    raw_nodes.append((s_node, s_terms, {}))
                    continue

                tools, err = await self._introspect_server(spec)
                if err is not None:
                    report.mcp_servers_unavailable += 1
                    report.warnings.append(err)
                    s_node, s_terms = self._build_node(
                        kind="mcp_server",
                        name=server_name,
                        scope=scope,
                        source="mcp_introspection",
                        source_uri=server_uri,
                        summary=f"Unavailable MCP server: {server_name}",
                        payload=json.dumps({"command": spec.command, "error": err}),
                        metadata={"diagnostic": err},
                        status="unavailable",
                    )
                    raw_nodes.append((s_node, s_terms, {}))
                    continue

                report.mcp_servers_ok += 1
                s_node, s_terms = self._build_node(
                    kind="mcp_server",
                    name=server_name,
                    scope=scope,
                    source="mcp_introspection",
                    source_uri=server_uri,
                    summary=f"Local stdio MCP server '{server_name}' ({len(tools)} tools)",
                    payload=json.dumps({"server": server_name, "tool_count": len(tools)}),
                )
                raw_nodes.append((s_node, s_terms, {}))
                for tool in tools:
                    if not isinstance(tool, dict) or not tool.get("name"):
                        continue
                    t_name = str(tool["name"])
                    full_name = f"mcp__{server_name}__{t_name}"
                    t_desc = str(tool.get("description") or f"MCP tool {full_name}")
                    t_schema = tool.get("inputSchema")
                    if not isinstance(t_schema, dict):
                        t_schema = {"type": "object", "properties": {}}
                    annotations = tool.get("annotations") or {}
                    t_policy = _extract_gate_policy(
                        annotations if isinstance(annotations, dict) else {}
                    )
                    if isinstance(annotations, dict):
                        if "readOnlyHint" in annotations:
                            t_policy.read_only_hint = bool(annotations["readOnlyHint"])
                        if "destructiveHint" in annotations:
                            t_policy.destructive_hint = bool(annotations["destructiveHint"])
                    t_uri = f"mcp://{server_name}/{t_name}"
                    active_mcp_uris.add(t_uri)
                    t_node, t_terms = self._build_node(
                        kind="tool",
                        name=full_name,
                        scope=scope,
                        source="mcp_introspection",
                        source_uri=t_uri,
                        summary=t_desc[:240],
                        payload=json.dumps(
                            {"server": server_name, "tool": t_name, "description": t_desc},
                            indent=2,
                        ),
                        schema_json=t_schema,
                        gate_policy=t_policy,
                        metadata={"server": server_name, "tool": t_name},
                    )
                    raw_nodes.append((t_node, t_terms, {}))
                    pending_mcp_edges.append((s_node.id, t_node.id))

        # Fit corpus TF-IDF only on full sync to avoid corrupting IDF weights on incremental updates
        if paths is None:
            corpus_docs = [(n.id, terms) for n, terms, _ in raw_nodes]
            if corpus_docs:
                self.embeddings.fit_corpus(corpus_docs)

        # Seed lookup maps with existing active nodes so incremental sync preserves explicit edges
        nodes_by_name: dict[tuple[str, str], CapabilityNode] = {}
        nodes_by_short_name: dict[str, CapabilityNode] = {}
        if paths is not None:
            for existing in self.repo.list_active_nodes(
                self.workspace_root, include_unavailable=True
            ):
                nodes_by_name[(existing.kind, existing.name)] = existing
                nodes_by_short_name[existing.name] = existing
                if existing.kind == "tool" and "tool" in existing.metadata:
                    nodes_by_short_name[str(existing.metadata["tool"])] = existing

        items: list[UpsertItem] = []
        for node, terms, _meta in raw_nodes:
            vec = self.embeddings.embed(terms)
            blob, norm = encode_sparse_vector(vec)
            emb = EmbeddingRecord(
                node_id=node.id,
                provider=self.embeddings.provider_id,
                dims=0,
                encoding="sparse_json",
                vector_blob=blob,
                norm=norm,
                version_hash=node.version_hash,
            )
            items.append(UpsertItem(node=node, searchable_terms=terms, embedding=emb))
            nodes_by_name[(node.kind, node.name)] = node
            nodes_by_short_name[node.name] = node
            if node.kind == "tool" and "tool" in node.metadata:
                nodes_by_short_name[str(node.metadata["tool"])] = node

        # Build explicit graph edges
        edges: list[CapabilityEdge] = []
        for s_id, t_id in pending_mcp_edges:
            edges.append(
                CapabilityEdge(source_id=s_id, target_id=t_id, relation="owns", origin="explicit")
            )

        for node, _terms, meta in raw_nodes:
            for req in _parse_str_list(meta.get("requires_skills")):
                target = nodes_by_name.get(("skill", req))
                if target and target.id != node.id:
                    edges.append(
                        CapabilityEdge(
                            source_id=node.id,
                            target_id=target.id,
                            relation="requires_skill",
                            origin="explicit",
                        )
                    )
            for req in _parse_str_list(meta.get("requires_agents")):
                target = nodes_by_name.get(("agent_preset", req))
                if target and target.id != node.id:
                    edges.append(
                        CapabilityEdge(
                            source_id=node.id,
                            target_id=target.id,
                            relation="requires_agent",
                            origin="explicit",
                        )
                    )
            for dep in _parse_str_list(meta.get("depends_on")):
                target = nodes_by_short_name.get(dep)
                if target and target.id != node.id:
                    edges.append(
                        CapabilityEdge(
                            source_id=node.id,
                            target_id=target.id,
                            relation="depends_on",
                            origin="explicit",
                        )
                    )
            if node.kind == "agent_preset":
                for tool_ref in _parse_str_list(node.metadata.get("tools")):
                    target = nodes_by_short_name.get(tool_ref)
                    if target and target.kind == "tool":
                        edges.append(
                            CapabilityEdge(
                                source_id=node.id,
                                target_id=target.id,
                                relation="owns",
                                origin="explicit",
                            )
                        )

        upserted, unchanged, edges_upserted = self.repo.upsert_nodes_batch(items, edges=edges)
        report.nodes_upserted = upserted
        report.nodes_unchanged = unchanged
        report.edges_upserted = edges_upserted

        # Remove stale entries on full sync
        if paths is None:
            report.nodes_removed += self.repo.delete_missing_source_uris(
                "filesystem", self.workspace_root, active_fs_uris
            )
            if introspect_mcp:
                report.nodes_removed += self.repo.delete_missing_source_uris(
                    "mcp_introspection", self.workspace_root, active_mcp_uris
                )
        else:
            # Remove deleted paths that were part of the incremental batch
            for p in paths:
                if not p.exists():
                    uri = Path(os.path.realpath(str(p))).as_posix()
                    active_nodes = self.repo.list_active_nodes(
                        self.workspace_root, include_unavailable=True
                    )
                    for n in active_nodes:
                        if n.source_uri == uri and self.repo.delete_node(n.id):
                            report.nodes_removed += 1

        _winners, conflicts = self.repo.resolve_precedence(self.workspace_root)
        report.conflicts.extend(conflicts)
        return report

    async def _introspect_server(
        self, spec: McpServerSpec
    ) -> tuple[list[dict[str, Any]], str | None]:
        try:
            tools = await self.mcp_bridge.list_server_tools(spec)
            return tools, None
        except Exception as exc:
            return [], f"MCP server {spec.name!r} introspection failed: {exc}"


def is_stale_on_disk(node: CapabilityNode) -> bool:
    """Return True if a filesystem node's underlying file mtime changed."""
    if node.source != "filesystem" or not node.source_uri:
        return False
    path = Path(node.source_uri)
    if not path.exists() or not is_contained_path(path, path.parent):
        return False
    try:
        recorded_mtime = node.metadata.get("mtime_ns")
        if recorded_mtime is None:
            return False
        return path.stat().st_mtime_ns != int(recorded_mtime)
    except OSError:
        return False
