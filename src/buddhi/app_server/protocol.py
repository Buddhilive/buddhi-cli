"""Canonical JSON-RPC 2.0 envelopes, error codes, and notification helpers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

# Standard JSON-RPC 2.0 error codes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

# Buddhi application error codes
SERVICE_DRAINING = -32000
UNAUTHORIZED = -32001
CONCURRENCY_LIMIT = -32002
RUNTIME_ERROR = -32003
APPROVAL_DENIED = -32004

# Explicitly excluded cloud-only namespaces (FR-006, clean-room audit §1.3)
EXCLUDED_PREFIXES = (
    "provider/login",
    "provider/logout",
    "mcp/oauth",
    "billing/",
    "account/",
    "subscription/",
    "dictation/",
    "voice/",
    "telemetry/",
)

# Methods permitted while daemon is draining (clean-room audit §1.5)
DRAIN_ALLOWED_METHODS = frozenset(
    {
        "initialize",
        "shutdown",
        "daemon.health",
        "system.info",
        "event/replay",
        "approval/respond",
        "approval/list",
        "thread/list",
        "thread/get",
        "turn/get",
        "turn/interrupt",
        "task.list",
        "task.get",
        "workflow/get",
        "workflow/list",
        "workflow/cancel",
        "model/list",
        "model/status",
        "skill/list",
        "rule/list",
        "hook/list",
        "mcp/list",
        "plugin/list",
        "settings/get",
    }
)

# Methods routed to the slow executor pool (cap 4)
SLOW_METHODS = frozenset(
    {
        "turn/start",
        "task.submit",
        "workflow/run",
        "model/pull",
        "terminal/exec",
        "thread/goal/verify",
    }
)


class RpcErrorBody(BaseModel):
    code: int
    message: str
    data: dict[str, Any] | None = None


class RpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


class RpcResponse(BaseModel):
    jsonrpc: str = "2.0"
    id: str | int | None
    result: Any = None
    error: RpcErrorBody | None = None

    def to_wire(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": self.id}
        if self.error is not None:
            payload["error"] = self.error.model_dump(exclude_none=True)
        else:
            payload["result"] = self.result
        return payload


class RpcNotification(BaseModel):
    jsonrpc: str = "2.0"
    method: str
    params: dict[str, Any] = Field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "method": self.method, "params": self.params}


class RpcError(Exception):
    """Structured JSON-RPC error raised inside handlers."""

    def __init__(self, code: int, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data

    def to_body(self) -> RpcErrorBody:
        return RpcErrorBody(code=self.code, message=self.message, data=self.data)
