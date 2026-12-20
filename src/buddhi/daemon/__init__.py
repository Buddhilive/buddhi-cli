"""BuddhiAI CLI 2.0 local JSON-RPC/WebSocket daemon and LiteRT-LM runner."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from buddhi.daemon.goal_loop import (
        EditPatch,
        GoalResult,
        GoalRunner,
        PatchValidator,
    )
    from buddhi.daemon.litert_adapter import (
        LiteRTError,
        LiteRTLMAdapter,
        MockLiteRTAdapter,
        ModelAdapter,
    )
    from buddhi.daemon.protocol import (
        DaemonDescriptor,
        JsonRpcError,
        JsonRpcNotification,
        JsonRpcRequest,
        JsonRpcResponse,
    )

__all__ = [
    "DaemonDescriptor",
    "EditPatch",
    "GoalResult",
    "GoalRunner",
    "JsonRpcError",
    "JsonRpcNotification",
    "JsonRpcRequest",
    "JsonRpcResponse",
    "LiteRTError",
    "LiteRTLMAdapter",
    "MockLiteRTAdapter",
    "ModelAdapter",
    "PatchValidator",
]


def __getattr__(name: str) -> Any:
    if name in (
        "DaemonDescriptor",
        "JsonRpcError",
        "JsonRpcNotification",
        "JsonRpcRequest",
        "JsonRpcResponse",
    ):
        from buddhi.daemon import protocol

        return getattr(protocol, name)
    if name in (
        "LiteRTError",
        "LiteRTLMAdapter",
        "MockLiteRTAdapter",
        "ModelAdapter",
    ):
        from buddhi.daemon import litert_adapter

        return getattr(litert_adapter, name)
    if name in ("EditPatch", "GoalResult", "GoalRunner", "PatchValidator"):
        from buddhi.daemon import goal_loop

        return getattr(goal_loop, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
