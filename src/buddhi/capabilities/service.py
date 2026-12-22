"""Facade for capability ingestion, retrieval, hydration, gating, invocation, and DB CRUD."""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any

from buddhi.agents_loader.hooks import HookTrustGate
from buddhi.capabilities.embeddings import (
    EmbeddingProvider,
    TfidfNgramProvider,
    encode_sparse_vector,
)
from buddhi.capabilities.gating import StateGatingEngine, apply_client_state_patch
from buddhi.capabilities.ingestion import (
    CapabilityIngestor,
    McpTrustGate,
    compute_version_hash,
    is_stale_on_disk,
    make_node_id,
)
from buddhi.capabilities.models import (
    CapabilityEdge,
    CapabilityNode,
    DbCapabilityInput,
    ExplainReport,
    InvocationTrace,
    RetrievalQuery,
    RetrievalSubgraph,
    SessionState,
    SyncReport,
    Tier2Payload,
    TraceOutcome,
)
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.safety import validate_capability_safety, validate_tool_arguments
from buddhi.core.approvals import ApprovalService
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.runtime.tokenizer import estimate_tokens
from buddhi.storage.capability_repository import (
    CapabilityRepository,
    EmbeddingRecord,
    UpsertItem,
)
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


def _tier2_from_node(node: CapabilityNode) -> Tier2Payload:
    return Tier2Payload(
        id=node.id,
        kind=node.kind,
        name=node.name,
        canonical_key=node.canonical_key,
        summary=node.summary_tier1,
        payload=node.payload_tier2,
        input_schema=node.input_schema,
        gate_policy=node.gate_policy,
        version=node.version,
        version_hash=node.version_hash,
        token_cost_tier2=node.token_cost_tier2,
        status=node.status,
    )


class CapabilityGraphService:
    """Single facade shared by MCP server, AgentRunner, and CLI."""

    def __init__(
        self,
        db: DatabaseManager,
        workspace: Path,
        mcp_bridge: McpToolBridge | None = None,
        *,
        repos: Repositories | None = None,
        approvals: ApprovalService | None = None,
        hook_gate: HookTrustGate | None = None,
        embeddings: EmbeddingProvider | None = None,
    ) -> None:
        self.db = db
        self.workspace = workspace.resolve()
        self.workspace_root = Path(os.path.realpath(str(self.workspace))).as_posix()
        self.repo = CapabilityRepository(db)
        self.embeddings: EmbeddingProvider = embeddings or TfidfNgramProvider()
        self.gating = StateGatingEngine()
        self.mcp_bridge = mcp_bridge or McpToolBridge(self.workspace)
        self.repos = repos
        self.approvals = approvals
        self.hook_gate = hook_gate
        self.mcp_trust = McpTrustGate(repos) if repos is not None else None
        self.ingestor = CapabilityIngestor(
            self.repo,
            self.embeddings,
            self.workspace,
            mcp_bridge=self.mcp_bridge,
            mcp_trust=self.mcp_trust,
        )
        self.retriever = CapabilityRetriever(self.repo, self.embeddings, self.gating)

    def _effective_workspace_root(self, workspace: str | None) -> str:
        if not workspace:
            return self.workspace_root
        return Path(os.path.realpath(workspace)).as_posix()

    async def sync_workspace(
        self,
        *,
        introspect_mcp: bool = True,
        paths: set[Path] | None = None,
        trust_mcp_override: bool = False,
    ) -> SyncReport:
        return await self.ingestor.sync_workspace(
            introspect_mcp=introspect_mcp,
            paths=paths,
            trust_mcp_override=trust_mcp_override,
        )

    def get_or_create_session(self, session_id: str) -> SessionState:
        existing = self.repo.get_session(session_id)
        if existing is not None:
            return existing
        created = SessionState(session_id=session_id, workspace=self.workspace_root)
        return self.repo.upsert_session(created)

    def update_state(
        self, session_id: str, patch: dict[str, Any]
    ) -> tuple[SessionState, list[str]]:
        current = self.get_or_create_session(session_id)
        updated, warnings = apply_client_state_patch(
            current, patch, workspace=self.workspace
        )
        saved = self.repo.upsert_session(updated)
        return saved, warnings

    def retrieve(self, query: RetrievalQuery) -> RetrievalSubgraph:
        session = self.repo.get_session(query.session_id) if query.session_id else None
        ws_root = self._effective_workspace_root(query.workspace)
        return self.retriever.retrieve(query, workspace_root=ws_root, session=session)

    def explain_retrieval(self, query: RetrievalQuery) -> ExplainReport:
        session = self.repo.get_session(query.session_id) if query.session_id else None
        ws_root = self._effective_workspace_root(query.workspace)
        return self.retriever.explain(query, workspace_root=ws_root, session=session)

    async def hydrate(
        self,
        capability_ids: list[str],
        *,
        session_id: str | None = None,
        refresh_stale: bool = True,
    ) -> list[Tier2Payload]:
        nodes = self.repo.hydrate_nodes(capability_ids)
        if refresh_stale and nodes:
            stale_paths = {
                Path(n.source_uri)
                for n in nodes
                if n.source_uri and is_stale_on_disk(n)
            }
            if stale_paths:
                await self.sync_workspace(introspect_mcp=False, paths=stale_paths)
                nodes = self.repo.hydrate_nodes(capability_ids)
            if any(n.source == "mcp_introspection" for n in nodes):
                await self.sync_workspace(introspect_mcp=True)
                nodes = self.repo.hydrate_nodes(capability_ids)

        payloads = [_tier2_from_node(n) for n in nodes]
        if session_id and payloads:
            session = self.get_or_create_session(session_id)
            merged = list(dict.fromkeys([*session.hydrated_ids, *(p.id for p in payloads)]))
            self.repo.upsert_session(session.model_copy(update={"hydrated_ids": merged}))
            for p in payloads:
                self.repo.record_trace_and_update_transition(
                    InvocationTrace(
                        trace_id=uuid.uuid4().hex,
                        session_id=session_id,
                        event_kind="hydrate",
                        prev_capability_id=session.last_capability_id,
                        capability_id=p.id,
                        phase=session.phase,
                        outcome="success",
                        latency_ms=0,
                    )
                )
        return payloads

    def evict_hydrated_for_phase(self, session_id: str) -> list[str]:
        """Evict hydrated Tier-2 IDs that are gated out under the session's current phase."""
        session = self.repo.get_session(session_id)
        if session is None or not session.hydrated_ids:
            return []
        nodes = self.repo.hydrate_nodes(session.hydrated_ids)
        kept: list[str] = []
        evicted: list[str] = []
        for node in nodes:
            if self.gating.evaluate(node, session).allowed:
                kept.append(node.id)
            else:
                evicted.append(node.id)
        if evicted:
            self.repo.upsert_session(
                session.model_copy(
                    update={
                        "hydrated_ids": kept,
                        "promoted_ids": [pid for pid in session.promoted_ids if pid in kept],
                    }
                )
            )
        return evicted

    def evict_hydrated_for_budget(self, session_id: str, token_budget: int) -> list[str]:
        """Evict oldest hydrated/promoted Tier-2 IDs until total Tier-2 cost fits budget."""
        session = self.repo.get_session(session_id)
        if session is None or not session.hydrated_ids:
            return []
        nodes_by_id = {n.id: n for n in self.repo.hydrate_nodes(session.hydrated_ids)}
        # Walk from most recently hydrated backwards so oldest entries are evicted first
        kept_rev: list[str] = []
        evicted: list[str] = []
        used = 0
        for nid in reversed(session.hydrated_ids):
            node = nodes_by_id.get(nid)
            if node is None:
                evicted.append(nid)
                continue
            cost = max(1, node.token_cost_tier2)
            if used + cost <= token_budget:
                kept_rev.append(nid)
                used += cost
            else:
                evicted.append(nid)
        if evicted:
            kept = list(reversed(kept_rev))
            kept_set = set(kept)
            self.repo.upsert_session(
                session.model_copy(
                    update={
                        "hydrated_ids": kept,
                        "promoted_ids": [pid for pid in session.promoted_ids if pid in kept_set],
                    }
                )
            )
        return evicted

    def set_promoted_ids(self, session_id: str, promoted_ids: list[str]) -> None:
        """Persist currently promoted downstream tool IDs into SQLite session state."""
        session = self.get_or_create_session(session_id)
        deduped = list(dict.fromkeys(promoted_ids))
        if deduped != session.promoted_ids:
            self.repo.upsert_session(session.model_copy(update={"promoted_ids": deduped}))

    async def invoke(
        self,
        capability_id: str,
        arguments: dict[str, Any],
        *,
        session_id: str | None = None,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        sid = session_id or "default"
        session = self.get_or_create_session(sid)
        prev_id = session.last_capability_id

        node = self.repo.get_node(capability_id)
        if node is not None and (
            is_stale_on_disk(node) or node.source == "mcp_introspection"
        ):
            await self.hydrate([capability_id], refresh_stale=True)
            node = self.repo.get_node(capability_id)
        if node is None:
            self.repo.record_trace_and_update_transition(
                InvocationTrace(
                    trace_id=uuid.uuid4().hex,
                    session_id=sid,
                    event_kind="invoke",
                    prev_capability_id=prev_id,
                    capability_id=capability_id,
                    phase=session.phase,
                    outcome="gated",
                    error_code="not_found",
                )
            )
            return {
                "ok": False,
                "error_code": "not_found",
                "error": f"Unknown capability ID: {capability_id!r}",
            }

        # Fail-closed state gating check before touching any subprocess
        decision = self.gating.evaluate(node, session, for_invocation=True)
        if not decision.allowed:
            self.repo.record_trace_and_update_transition(
                InvocationTrace(
                    trace_id=uuid.uuid4().hex,
                    session_id=sid,
                    event_kind="invoke",
                    prev_capability_id=prev_id,
                    capability_id=node.id,
                    phase=session.phase,
                    outcome="gated",
                    error_code="precondition_unmet",
                )
            )
            return {
                "ok": False,
                "error_code": "precondition_unmet",
                "error": decision.reason,
                "unmet_preconditions": decision.unmet_preconditions,
            }

        # Validate arguments against freshly hydrated schema
        if node.kind == "tool":
            schema_errors = validate_tool_arguments(arguments, node.input_schema)
            if schema_errors:
                self.repo.record_trace_and_update_transition(
                    InvocationTrace(
                        trace_id=uuid.uuid4().hex,
                        session_id=sid,
                        event_kind="invoke",
                        prev_capability_id=prev_id,
                        capability_id=node.id,
                        phase=session.phase,
                        outcome="gated",
                        error_code="invalid_arguments",
                    )
                )
                return {
                    "ok": False,
                    "error_code": "invalid_arguments",
                    "error": "; ".join(schema_errors),
                    "validation_errors": schema_errors,
                }

        # Trusted PreToolUse hooks
        if self.hook_gate is not None:
            hook_results = self.hook_gate.run_event(
                self.workspace,
                "PreToolUse",
                {"tool": node.name, "capability_id": node.id, "arguments": arguments},
            )
            for hr in hook_results:
                if hr.get("blocked") or hr.get("exit_code", 0) != 0:
                    self.repo.record_trace_and_update_transition(
                        InvocationTrace(
                            trace_id=uuid.uuid4().hex,
                            session_id=sid,
                            event_kind="invoke",
                            prev_capability_id=prev_id,
                            capability_id=node.id,
                            phase=session.phase,
                            outcome="gated",
                            error_code="blocked_by_hook",
                        )
                    )
                    return {
                        "ok": False,
                        "error_code": "blocked_by_hook",
                        "error": str(hr.get("message") or hr.get("stderr") or "Blocked by hook"),
                    }

        # ApprovalService risk gate (fail closed on HARD_DENY / unapproved HIGH_RISK in non_tty)
        if self.approvals is not None and node.kind == "tool":
            effective_risk = node.gate_policy.risk_level
            if node.gate_policy.requires_approval and effective_risk != "hard_deny":
                effective_risk = "high_risk"
            risk = self.approvals.classify_risk(
                node.name,
                arguments,
                workspace=self.workspace,
                read_only_hint=node.gate_policy.read_only_hint,
                destructive_hint=node.gate_policy.destructive_hint,
                explicit_risk_level=effective_risk,
            )
            if risk in {"hard_deny", "high_risk"}:
                if thread_id is None:
                    self.repo.record_trace_and_update_transition(
                        InvocationTrace(
                            trace_id=uuid.uuid4().hex,
                            session_id=sid,
                            event_kind="invoke",
                            prev_capability_id=prev_id,
                            capability_id=node.id,
                            phase=session.phase,
                            outcome="gated",
                            error_code="approval_required",
                        )
                    )
                    return {
                        "ok": False,
                        "error_code": "approval_required",
                        "error": f"Tool {node.name!r} classified as {risk} and requires approval.",
                    }
                approved, approval_reason = await self.approvals.request_approval(
                    thread_id=thread_id,
                    turn_id=None,
                    call_id=None,
                    tool_name=node.name,
                    args=arguments,
                    workspace=self.workspace,
                    read_only_hint=node.gate_policy.read_only_hint,
                    destructive_hint=node.gate_policy.destructive_hint,
                    explicit_risk_level=effective_risk,
                )
                if not approved:
                    self.repo.record_trace_and_update_transition(
                        InvocationTrace(
                            trace_id=uuid.uuid4().hex,
                            session_id=sid,
                            event_kind="invoke",
                            prev_capability_id=prev_id,
                            capability_id=node.id,
                            phase=session.phase,
                            outcome="gated",
                            error_code="approval_denied",
                        )
                    )
                    return {
                        "ok": False,
                        "error_code": "approval_denied",
                        "error": approval_reason or f"Invocation of {node.name!r} was denied.",
                    }

        # Proxy execution for MCP tools
        if node.kind == "tool":
            parsed = McpToolBridge.parse_mcp_tool_name(node.name)
            if parsed is None:
                return {
                    "ok": False,
                    "error_code": "not_invocable",
                    "error": f"Tool {node.name!r} is not a local MCP tool.",
                }
            server_name, tool_name = parsed
            if (
                node.scope == "workspace"
                and self.mcp_trust is not None
                and not self.mcp_trust.is_trusted(self.workspace)
            ):
                self.repo.record_trace_and_update_transition(
                    InvocationTrace(
                        trace_id=uuid.uuid4().hex,
                        session_id=sid,
                        event_kind="invoke",
                        prev_capability_id=prev_id,
                        capability_id=node.id,
                        phase=session.phase,
                        outcome="gated",
                        error_code="untrusted_mcp_config",
                    )
                )
                return {
                    "ok": False,
                    "error_code": "untrusted_mcp_config",
                    "error": (
                        "Workspace .agents/mcp_config.json changed or is untrusted; "
                        "run `buddhi mcp trust`."
                    ),
                }
            result = await self.mcp_bridge.call_tool(
                server_name,
                tool_name,
                arguments,
                workspace=self.workspace,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            is_err = "error" in result
            outcome: TraceOutcome = "error" if is_err else "success"
            self.repo.record_trace_and_update_transition(
                InvocationTrace(
                    trace_id=uuid.uuid4().hex,
                    session_id=sid,
                    event_kind="invoke",
                    prev_capability_id=prev_id,
                    capability_id=node.id,
                    phase=session.phase,
                    outcome=outcome,
                    latency_ms=latency_ms,
                    error_code="downstream_error" if is_err else None,
                )
            )
            if not is_err:
                self._mark_completed(sid, node.id, node.name)
                return {"ok": True, "capability_id": node.id, "result": result}
            return {
                "ok": False,
                "capability_id": node.id,
                "error_code": "downstream_error",
                "error": str(result["error"]),
            }

        # Non-tool capabilities (skills/workflows) can be marked acknowledged/completed
        latency_ms = int((time.perf_counter() - started) * 1000)
        self.repo.record_trace_and_update_transition(
            InvocationTrace(
                trace_id=uuid.uuid4().hex,
                session_id=sid,
                event_kind="invoke",
                prev_capability_id=prev_id,
                capability_id=node.id,
                phase=session.phase,
                outcome="success",
                latency_ms=latency_ms,
            )
        )
        self._mark_completed(sid, node.id, node.name)
        return {
            "ok": True,
            "capability_id": node.id,
            "kind": node.kind,
            "name": node.name,
            "payload": node.payload_tier2,
        }

    def _mark_completed(self, session_id: str, capability_id: str, short_name: str) -> None:
        session = self.get_or_create_session(session_id)
        completed = list(
            dict.fromkeys([*session.completed_capabilities, capability_id, short_name])
        )
        self.repo.upsert_session(
            session.model_copy(
                update={
                    "completed_capabilities": completed,
                    "last_capability_id": capability_id,
                }
            )
        )

    def upsert_db_capability(self, spec: DbCapabilityInput) -> CapabilityNode:
        """Create or update a database-backed capability record with safety enforcement."""
        validate_capability_safety(
            content_text=spec.payload_tier2,
            attachments=spec.attachments,
        )
        ws_root = self.workspace_root if spec.scope == "workspace" else ""
        nid = make_node_id(spec.kind, spec.name, spec.scope, "database", ws_root)
        canonical_key = f"{spec.kind}:{spec.name}"
        vhash = compute_version_hash(
            spec.summary_tier1, spec.payload_tier2, spec.input_schema, spec.gate_policy
        )
        node = CapabilityNode(
            id=nid,
            kind=spec.kind,
            name=spec.name,
            canonical_key=canonical_key,
            scope=spec.scope,
            workspace_root=ws_root,
            source="database",
            source_uri=None,
            summary_tier1=spec.summary_tier1,
            payload_tier2=spec.payload_tier2,
            input_schema=spec.input_schema,
            gate_policy=spec.gate_policy,
            metadata={**spec.metadata, "attachments": spec.attachments},
            token_cost_tier1=max(1, estimate_tokens(f"{canonical_key}: {spec.summary_tier1}")),
            token_cost_tier2=estimate_tokens(spec.payload_tier2)
            + estimate_tokens(json.dumps(spec.input_schema)),
            version_hash=vhash,
            enabled=spec.enabled,
            status="active" if spec.enabled else "disabled",
        )
        terms = f"{spec.name} {canonical_key} {spec.summary_tier1} {spec.payload_tier2[:600]}"
        vec = self.embeddings.embed(terms)
        blob, norm = encode_sparse_vector(vec)
        emb = EmbeddingRecord(
            node_id=nid,
            provider=self.embeddings.provider_id,
            dims=0,
            encoding="sparse_json",
            vector_blob=blob,
            norm=norm,
            version_hash=vhash,
        )
        explicit_edges = [
            CapabilityEdge(source_id=nid, target_id=tgt, relation=rel, origin="explicit")
            for tgt, rel in spec.edges
        ]
        saved, _changed = self.repo.upsert_node(
            UpsertItem(
                node=node,
                searchable_terms=terms,
                explicit_edges=explicit_edges,
                embedding=emb,
            )
        )
        return saved

    def set_enabled(self, capability_id: str, enabled: bool) -> CapabilityNode | None:
        return self.repo.set_node_enabled(capability_id, enabled)

    def list_capabilities(
        self,
        *,
        include_unavailable: bool = True,
    ) -> tuple[list[CapabilityNode], list[str]]:
        nodes = self.repo.list_active_nodes(
            self.workspace_root, include_unavailable=include_unavailable
        )
        _winners, conflicts = self.repo.resolve_precedence(self.workspace_root)
        return nodes, conflicts
