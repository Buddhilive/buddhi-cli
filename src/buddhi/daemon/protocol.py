"""JSON-RPC 2.0 wire envelopes, daemon descriptor, and transport constants."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

JSONRPC_VERSION = "2.0"

# Standard JSON-RPC 2.0 error codes
ERR_PARSE = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL = -32603
ERR_SERVICE_DRAINING = -32000

# WebSocket close codes
WS_CLOSE_NORMAL = 1000
WS_CLOSE_GOING_AWAY = 1001
WS_CLOSE_UNSUPPORTED_DATA = 1003
WS_CLOSE_TRY_AGAIN_LATER = 1013

# Transport and backpressure limits
DEFAULT_DAEMON_HOST = "127.0.0.1"
DEFAULT_DAEMON_PORT = 7420
DEFAULT_MAX_TOKEN_BUDGET = 8000
MAX_WS_CLIENTS = 32
MAX_OUTBOX_FRAMES = 1024
MAX_OUTBOX_BYTES = 8 * 1024 * 1024
MAX_INBOX_BYTES = 4 * 1024 * 1024
WS_HEARTBEAT_INTERVAL_S = 30.0
WS_HEARTBEAT_TIMEOUT_S = 2.0
NORMAL_CONCURRENCY_CAP = 8
SLOW_CONCURRENCY_CAP = 4

# Allowed daemon RPC methods (local-only; zero cloud/auth/telemetry endpoints)
DAEMON_RPC_METHODS: frozenset[str] = frozenset(
    {
        "initialize",
        "shutdown",
        "daemon.health",
        "session.create",
        "task.submit",
        "task.list",
        "task.get",
        "graph.query",
        "memory.search",
        "event/replay",
        "goal.status",
        "goal.pause",
        "goal.resume",
        "goal.reopen",
        "goal.clear",
        "goal.checks",
    }
)

DRAIN_ALLOWED_METHODS: frozenset[str] = frozenset(
    {
        "initialize",
        "shutdown",
        "daemon.health",
        "task.list",
        "task.get",
        "event/replay",
        "goal.status",
    }
)

TaskPhase = Literal["context", "reason", "tool", "verify"]


@dataclass(frozen=True)
class JsonRpcError:
    """JSON-RPC 2.0 error object."""

    code: int
    message: str
    data: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data is not None:
            payload["data"] = self.data
        return payload


@dataclass(frozen=True)
class JsonRpcRequest:
    """JSON-RPC 2.0 request envelope."""

    id: str | int
    method: str
    params: dict[str, Any] = field(default_factory=dict)
    jsonrpc: str = JSONRPC_VERSION

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> JsonRpcRequest:
        if not isinstance(raw, dict):
            raise TypeError("Request payload must be a JSON object")
        if raw.get("jsonrpc") != JSONRPC_VERSION:
            raise ValueError("jsonrpc must be '2.0'")
        req_id = raw.get("id")
        if (
            req_id is None
            or isinstance(req_id, bool)
            or not isinstance(req_id, (str, int))
        ):
            raise ValueError("id must be a string or integer")
        method = raw.get("method")
        if not isinstance(method, str) or not method.strip():
            raise ValueError("method must be a non-empty string")
        params = raw.get("params", {})
        if params is None:
            params = {}
        if not isinstance(params, dict):
            raise TypeError("params must be an object")
        return cls(id=req_id, method=method, params=params)


@dataclass(frozen=True)
class JsonRpcResponse:
    """JSON-RPC 2.0 response envelope (success or error)."""

    id: str | int | None
    result: Any = None
    error: JsonRpcError | None = None
    jsonrpc: str = JSONRPC_VERSION

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": self.jsonrpc, "id": self.id}
        if self.error is not None:
            payload["error"] = self.error.to_dict()
        else:
            payload["result"] = self.result
        return payload


@dataclass(frozen=True)
class JsonRpcNotification:
    """JSON-RPC 2.0 notification envelope (omits ``id``)."""

    method: str
    params: dict[str, Any] = field(default_factory=dict)
    jsonrpc: str = JSONRPC_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {"jsonrpc": self.jsonrpc, "method": self.method, "params": self.params}


@dataclass(frozen=True)
class DaemonDescriptor:
    """Runtime metadata written atomically to ``.buddhi/daemon.json``."""

    pid: int
    host: str
    port: int
    workspace: str
    instance_id: str
    started_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> DaemonDescriptor:
        return cls(
            pid=int(raw["pid"]),
            host=str(raw["host"]),
            port=int(raw["port"]),
            workspace=str(raw["workspace"]),
            instance_id=str(raw.get("instance_id", "")),
            started_at=str(raw.get("started_at", "")),
        )


@dataclass(frozen=True)
class TaskStreamParams:
    """Payload for ``task.stream`` WebSocket notifications."""

    task_id: str
    phase: TaskPhase
    token_usage: int
    log_line: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ServerWarningParams:
    """Payload for ``server.warning`` WebSocket notifications."""

    code: str
    message: str
    task_id: str | None = None
    session_id: str | None = None
    active_tokens: int | None = None
    max_token_budget: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


def error_response(
    req_id: str | int | None,
    code: int,
    message: str,
    data: dict[str, Any] | None = None,
) -> JsonRpcResponse:
    """Helper to construct a standard JSON-RPC 2.0 error response."""
    return JsonRpcResponse(
        id=req_id, error=JsonRpcError(code=code, message=message, data=data)
    )


def ok_response(req_id: str | int, result: Any) -> JsonRpcResponse:
    """Helper to construct a standard JSON-RPC 2.0 success response."""
    return JsonRpcResponse(id=req_id, result=result)
