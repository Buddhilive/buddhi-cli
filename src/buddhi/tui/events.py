"""Typed domain event normalization from daemon JSON-RPC notifications."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DomainEvent:
    """Normalized TUI event derived from daemon notifications."""

    kind: str  # "delta" | "tool" | "approval" | "replay_gap" | "turn_done" | "error" | "other"
    turn_id: str | None = None
    text: str = ""
    tool_name: str = ""
    status: str = ""
    token_usage: int = 0
    raw: dict[str, Any] | None = None


def normalize_rpc_event(method: str, params: dict[str, Any]) -> DomainEvent:
    """Map raw daemon notification `(method, params)` to a typed `DomainEvent`."""
    turn_id = params.get("turn_id")
    turn_str = turn_id if isinstance(turn_id, str) and turn_id else None

    if method == "item.delta":
        return DomainEvent(
            kind="delta",
            turn_id=turn_str,
            text=str(params.get("delta") or ""),
            raw=params,
        )
    if method == "task.stream" and params.get("phase") == "tool":
        return DomainEvent(
            kind="tool",
            turn_id=turn_str,
            tool_name=str(params.get("log_line") or "tool"),
            status=str(params.get("status") or "running"),
            token_usage=int(params.get("token_usage") or 0),
            raw=params,
        )
    if method == "approval.requested":
        return DomainEvent(
            kind="approval",
            turn_id=turn_str,
            tool_name=str(params.get("tool_name") or "tool"),
            text=str(params.get("args_summary") or ""),
            status=str(params.get("risk_level") or "mutating_workspace"),
            raw=params,
        )
    if method == "replay.gap":
        return DomainEvent(kind="replay_gap", turn_id=turn_str, raw=params)
    if method in {"turn.completed", "turn.done"}:
        return DomainEvent(
            kind="turn_done",
            turn_id=turn_str,
            status=str(params.get("status") or "completed"),
            raw=params,
        )
    if method == "turn.error":
        return DomainEvent(
            kind="error",
            turn_id=turn_str,
            text=str(params.get("message") or "Turn failed"),
            raw=params,
        )
    if method == "thread.updated":
        status = str(params.get("status") or "")
        if status == "error":
            return DomainEvent(
                kind="error",
                turn_id=turn_str,
                text=str(params.get("error") or params.get("message") or "Turn failed"),
                status=status,
                raw=params,
            )
        if status in {"completed", "interrupted"}:
            return DomainEvent(
                kind="turn_done",
                turn_id=turn_str,
                status=status,
                raw=params,
            )
    if method == "server.warning":
        code = str(params.get("code") or "")
        msg = str(params.get("message") or code or "Server warning")
        kind = "error" if code == "LITERT_UNAVAILABLE" else "warning"
        return DomainEvent(kind=kind, turn_id=turn_str, text=msg, status=code, raw=params)
    return DomainEvent(kind="other", turn_id=turn_str, raw=params)
