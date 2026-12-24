"""The 4 capability MCP tools: discover, load, set_state, upsert."""

from __future__ import annotations

import json
import time
from typing import Any

from buddhi.capabilities.embeddings import EmbeddingProvider
from buddhi.capabilities.retrieval import CapabilityRetriever
from buddhi.capabilities.session import SessionTracker
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import (
    DEFAULT_DISCOVERY_BUDGET,
    DEFAULT_DISCOVERY_TOP_K,
    DEFAULT_LOAD_BUDGET,
    normalize_phase,
)
from buddhi.core.models import CapabilityEdge, StatePreconditions
from buddhi.core.paths import compute_repo_id, repo_scope_for, resolve_repo_root
from buddhi.core.security import ValidationError
from buddhi.metrics import record_event


def exec_discover_capabilities(
    store: CapabilityStore,
    tracker: SessionTracker,
    embedding_provider: EmbeddingProvider | None,
    *,
    intent: str,
    types: list[str] | None = None,
    phase: str | None = None,
    active_files: list[str] | None = None,
    top_k: int = DEFAULT_DISCOVERY_TOP_K,
    token_budget: int = DEFAULT_DISCOVERY_BUDGET,
    strict_gating: bool = True,
    include_gated: bool = False,
    cwd: str | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    repo_scope = repo_scope_for(repo_root)
    state = tracker.get(repo_id=repo_id)
    if phase is not None:
        state.phase = normalize_phase(phase)
    if active_files is not None:
        state.active_files = [f.replace("\\", "/") for f in active_files]

    retriever = CapabilityRetriever(store, embedding_provider=embedding_provider)
    payload = retriever.discover(
        intent,
        repo_scope=repo_scope,
        types=types,
        state=state,
        top_k=top_k,
        token_budget=token_budget,
        strict_gating=strict_gating,
        include_gated=include_gated,
    )
    duration_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    results = payload.get("results") or []
    gated_out = payload.get("gated_out") or []
    invocations: list[tuple[str, str, int | None, float | None]] = [
        (str(hit["id"]), "matched", idx, float(hit.get("score") or 0.0))
        for idx, hit in enumerate(results, start=1)
        if hit.get("id")
    ]
    invocations.extend(
        (str(item["id"]), "gated", None, None)
        for item in gated_out
        if isinstance(item, dict) and item.get("id")
    )
    diag = payload.get("diagnostics") or {}
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_discover_capabilities",
        repo_id=repo_id,
        phase=state.phase,
        query_text=intent,
        result_count=len(results),
        gated_count=len(gated_out),
        est_tokens=sum(int(h.get("est_tokens") or 0) for h in results),
        duration_ms=duration_ms,
        metadata={
            "mode": diag.get("mode", "fts5"),
            "top_k": top_k,
            "strict_gating": strict_gating,
        },
        invocations=invocations,
    )
    return json.dumps(payload, indent=2)


def exec_load_capabilities(
    store: CapabilityStore,
    tracker: SessionTracker,
    *,
    ids: list[str],
    max_depth: int = 2,
    token_budget: int = DEFAULT_LOAD_BUDGET,
    include_optional: bool = False,
    include_resources: bool = False,
    cwd: str | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    retriever = CapabilityRetriever(store)
    bundle = retriever.load_subgraph(
        ids,
        max_depth=max_depth,
        token_budget=token_budget,
        include_optional=include_optional,
        include_resources=include_resources,
    )
    loaded_ids = [n.id for n in bundle.nodes]
    if loaded_ids:
        tracker.record_loaded(loaded_ids, repo_id=repo_id)
    duration_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    requested = set(ids)
    invocations: list[tuple[str, str, int | None, float | None]] = [
        (n.id, "loaded" if n.id in requested else "dependency", idx, None)
        for idx, n in enumerate(bundle.nodes, start=1)
    ]
    bundle_dict = bundle.to_dict()
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_load_capabilities",
        repo_id=repo_id,
        result_count=len(bundle.nodes),
        est_tokens=int(bundle_dict.get("estimated_tokens") or 0),
        duration_ms=duration_ms,
        metadata={"requested": len(ids), "max_depth": max_depth},
        invocations=invocations,
    )
    return json.dumps(bundle_dict, indent=2)


def exec_set_state(
    store: CapabilityStore,
    tracker: SessionTracker,
    *,
    phase: str | None = None,
    active_files: list[str] | None = None,
    loaded_ids: list[str] | None = None,
    last_outcome: str | None = None,
    reset: bool = False,
    cwd: str | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    repo_scope = f"repo:{repo_id}"
    state = tracker.update(
        repo_id=repo_id,
        phase=phase,
        active_files=active_files,
        loaded_ids=loaded_ids,
        last_outcome=last_outcome,
        reset=reset,
    )
    unlocked: list[dict[str, str]] = []
    if state.loaded_ids:
        edges = store.get_outgoing_edges(state.loaded_ids[:5])
        seen: set[str] = set()
        for e in edges:
            if e.target_id in state.loaded_ids or e.target_id in seen:
                continue
            target = store.get_by_id(e.target_id)
            if target is None or (target.scope != "global" and target.scope != repo_scope):
                continue
            seen.add(target.id)
            unlocked.append(
                {
                    "id": target.id,
                    "type": target.type,
                    "name": target.name,
                    "summary": target.summary,
                    "reason": f"via {e.relation} from {e.source_id}",
                }
            )
    duration_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    record_event(
        source="mcp",
        tool_or_cmd="buddhi_set_state",
        repo_id=repo_id,
        phase=state.phase,
        result_count=len(unlocked),
        duration_ms=duration_ms,
        metadata={"reset": reset, "last_outcome": last_outcome},
    )
    return json.dumps({"state": state.to_dict(), "unlocked_hints": unlocked[:8]}, indent=2)


def exec_upsert_capability(
    store: CapabilityStore,
    *,
    action: str,
    name: str,
    cap_type: str,
    scope: str = "repo",
    summary: str = "",
    body: str = "",
    title: str | None = None,
    tags: list[str] | None = None,
    preconditions: dict[str, Any] | None = None,
    edges: list[dict[str, Any]] | None = None,
    resources: dict[str, str] | None = None,
    origin: str = "agent-staged",
    cwd: str | None = None,
) -> str:
    t0 = time.perf_counter_ns()
    repo_root = resolve_repo_root(cwd)
    repo_id = compute_repo_id(repo_root)
    resolved_scope = "global" if scope == "global" else f"repo:{repo_id}"
    try:
        if action == "delete":
            from buddhi.core.paths import make_capability_id

            target_id = make_capability_id(resolved_scope, cap_type, name)
            deleted = store.delete_capability(target_id, force=False)
            record_event(
                source="mcp",
                tool_or_cmd="buddhi_upsert_capability",
                repo_id=repo_id,
                action="delete",
                result_count=1 if deleted else 0,
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
                invocations=[(target_id, "mutated", None, None)],
            )
            return json.dumps({"status": "ok", "id": target_id, "deleted": deleted}, indent=2)
        if action != "upsert":
            record_event(
                source="mcp",
                tool_or_cmd="buddhi_upsert_capability",
                repo_id=repo_id,
                action=action,
                status="error",
                error_code="invalid_action",
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            )
            return json.dumps(
                {
                    "status": "error",
                    "error": {"code": "invalid_action", "message": f"Unknown action {action!r}."},
                },
                indent=2,
            )

        from buddhi.core.paths import make_capability_id

        src_id = make_capability_id(resolved_scope, cap_type, name)
        parsed_edges: list[CapabilityEdge] | None = None
        if edges is not None:
            parsed_edges = [
                CapabilityEdge(
                    source_id=src_id,
                    target_id=str(e["target_id"]),
                    relation=e["relation"],
                    weight=float(e.get("weight", 1.0)),
                )
                for e in edges
            ]
        parsed_res: dict[str, tuple[str, bytes]] | None = None
        if resources is not None:
            parsed_res = {
                rel: ("text/markdown" if rel.endswith(".md") else "text/plain", text.encode("utf-8"))
                for rel, text in resources.items()
            }

        node, _ = store.upsert_capability(
            name=name,
            cap_type=cap_type,
            scope=resolved_scope,
            title=title,
            summary=summary or name,
            body=body,
            tags=tags,
            preconditions=StatePreconditions.from_dict(preconditions),
            edges=parsed_edges,
            resources=parsed_res,
            origin=origin,
        )
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_upsert_capability",
            repo_id=repo_id,
            action="upsert",
            result_count=1,
            est_tokens=node.estimated_tokens,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            invocations=[(node.id, "mutated", None, None)],
        )
        return json.dumps(
            {
                "status": "ok",
                "id": node.id,
                "content_hash": node.content_hash,
                "est_tokens": node.estimated_tokens,
            },
            indent=2,
        )
    except (ValidationError, KeyError, ValueError) as exc:
        code = exc.code if isinstance(exc, ValidationError) else "validation_error"
        msg = exc.message if isinstance(exc, ValidationError) else str(exc)
        record_event(
            source="mcp",
            tool_or_cmd="buddhi_upsert_capability",
            repo_id=repo_id,
            action=action,
            status="error",
            error_code=code,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        )
        return json.dumps({"status": "error", "error": {"code": code, "message": msg}}, indent=2)
