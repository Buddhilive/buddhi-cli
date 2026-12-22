"""Constant 4-tool MCP surface (<1,000 tokens) and optional dynamic tool promotion."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from buddhi.app_server.protocol import INVALID_PARAMS, RpcError
from buddhi.capabilities.models import RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService

CAPABILITY_META_TOOLS: list[dict[str, Any]] = [
    {
        "name": "capability_retrieve",
        "description": (
            "Retrieve a budgeted Tier-1 capability subgraph (tools, skills, rules, workflows)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "intent": {"type": "string"},
                "active_files": {"type": "array", "items": {"type": "string"}},
                "kinds": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer", "default": 12},
                "token_budget": {"type": "integer", "default": 1500},
                "max_depth": {"type": "integer", "default": 1},
                "include_locked": {"type": "boolean", "default": False},
            },
            "required": ["intent"],
        },
    },
    {
        "name": "capability_hydrate",
        "description": (
            "Lazy-load full Tier-2 schemas and markdown payloads for selected capability IDs."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["ids"],
        },
    },
    {
        "name": "capability_invoke",
        "description": (
            "Invoke a gated local capability/MCP tool after precondition and schema checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "capability_id": {"type": "string"},
                "arguments": {"type": "object"},
            },
            "required": ["capability_id"],
        },
    },
    {
        "name": "capability_state",
        "description": "Read or update session workflow state (phase, active_files, token_budget).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "phase": {"type": "string"},
                "active_files": {"type": "array", "items": {"type": "string"}},
                "token_budget": {"type": "integer"},
            },
        },
    },
]

CAPABILITY_META_TOOL_NAMES: frozenset[str] = frozenset(
    t["name"] for t in CAPABILITY_META_TOOLS
)


def _text_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = payload if isinstance(payload, str) else json.dumps(payload, indent=2)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


class PromotedToolRegistry:
    """Tracks per-session promoted downstream MCP tool schemas for list_changed mode."""

    def __init__(self) -> None:
        self._by_session: dict[str, dict[str, dict[str, Any]]] = {}

    def promote(
        self,
        session_id: str,
        capability_id: str,
        *,
        name: str,
        description: str,
        schema_json: dict[str, Any],
    ) -> bool:
        bucket = self._by_session.setdefault(session_id, {})
        entry = {
            "name": name,
            "description": description[:240],
            "inputSchema": schema_json or {"type": "object", "properties": {}},
            "_capability_id": capability_id,
        }
        changed = bucket.get(capability_id) != entry
        bucket[capability_id] = entry
        return changed

    def evict(self, session_id: str, capability_ids: list[str]) -> bool:
        bucket = self._by_session.get(session_id)
        if not bucket:
            return False
        removed = False
        for cid in capability_ids:
            if bucket.pop(cid, None) is not None:
                removed = True
        return removed

    def list_capability_ids(self, session_id: str) -> list[str]:
        bucket = self._by_session.get(session_id) or {}
        return list(bucket.keys())

    def list_tools(self, session_id: str) -> list[dict[str, Any]]:
        bucket = self._by_session.get(session_id) or {}
        return [
            {k: v for k, v in entry.items() if not k.startswith("_")}
            for entry in bucket.values()
        ]

    def resolve_capability_id(self, session_id: str, tool_name: str) -> str | None:
        bucket = self._by_session.get(session_id) or {}
        for cid, entry in bucket.items():
            if entry.get("name") == tool_name:
                return cid
        return None


async def dispatch_capability_meta_tool(
    service: CapabilityGraphService,
    name: str,
    arguments: dict[str, Any],
    *,
    session_id: str,
    thread_id: str | None = None,
    promote_tools: bool = False,
    promoted: PromotedToolRegistry | None = None,
    notify_list_changed: Callable[[], Awaitable[None]] | None = None,
) -> dict[str, Any] | None:
    """Execute one of the 4 capability meta-tools; return None if name is not a meta-tool."""
    if name == "capability_retrieve":
        intent = str(arguments.get("intent") or "").strip()
        if not intent:
            raise RpcError(INVALID_PARAMS, "Missing required argument: 'intent'")
        query = RetrievalQuery(
            intent=intent,
            session_id=session_id,
            active_files=[str(f) for f in (arguments.get("active_files") or [])],
            kinds=arguments.get("kinds"),
            top_k=int(arguments.get("top_k", 12)),
            token_budget=int(arguments.get("token_budget", 1500)),
            max_depth=int(arguments.get("max_depth", 1)),
            include_locked=bool(arguments.get("include_locked", False)),
        )
        subgraph = service.retrieve(query)
        return _text_result(subgraph.model_dump())

    if name == "capability_hydrate":
        raw_ids = arguments.get("ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            raise RpcError(INVALID_PARAMS, "Argument 'ids' must be a non-empty list.")
        ids = [str(i) for i in raw_ids]
        payloads = await service.hydrate(ids, session_id=session_id)
        if promote_tools and promoted is not None:
            changed = False
            for p in payloads:
                if p.kind == "tool":
                    changed = (
                        promoted.promote(
                            session_id,
                            p.id,
                            name=p.name,
                            description=p.summary,
                            schema_json=p.input_schema,
                        )
                        or changed
                    )
            if changed:
                service.set_promoted_ids(session_id, promoted.list_capability_ids(session_id))
                if notify_list_changed is not None:
                    await notify_list_changed()
        return _text_result([p.model_dump() for p in payloads])

    if name == "capability_invoke":
        cap_id = str(arguments.get("capability_id") or "").strip()
        if not cap_id:
            raise RpcError(INVALID_PARAMS, "Missing required argument: 'capability_id'")
        call_args = arguments.get("arguments") or {}
        if not isinstance(call_args, dict):
            raise RpcError(INVALID_PARAMS, "Argument 'arguments' must be a JSON object.")
        outcome = await service.invoke(
            cap_id,
            call_args,
            session_id=session_id,
            thread_id=thread_id,
        )
        return _text_result(outcome, is_error=not bool(outcome.get("ok")))

    if name == "capability_state":
        if not arguments:
            state = service.get_or_create_session(session_id)
            return _text_result({"state": state.model_dump(), "warnings": []})
        try:
            state, warnings = service.update_state(session_id, arguments)
        except ValueError as exc:
            raise RpcError(INVALID_PARAMS, str(exc)) from exc
        evicted_phase = service.evict_hydrated_for_phase(session_id)
        evicted_budget = (
            service.evict_hydrated_for_budget(session_id, state.token_budget)
            if "token_budget" in arguments
            else []
        )
        evicted = list(dict.fromkeys([*evicted_phase, *evicted_budget]))
        if promote_tools and promoted is not None and evicted:
            removed = promoted.evict(session_id, evicted)
            service.set_promoted_ids(session_id, promoted.list_capability_ids(session_id))
            if removed and notify_list_changed is not None:
                await notify_list_changed()
        return _text_result({"state": state.model_dump(), "warnings": warnings})

    return None
