"""JSON-RPC 2.0 dispatcher with dual concurrency pools (8 normal / 4 slow) and drain gate."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from buddhi.app_server.protocol import (
    DRAIN_ALLOWED_METHODS,
    EXCLUDED_PREFIXES,
    INTERNAL_ERROR,
    INVALID_PARAMS,
    METHOD_NOT_FOUND,
    SERVICE_DRAINING,
    SLOW_METHODS,
    RpcError,
    RpcErrorBody,
    RpcRequest,
    RpcResponse,
)

RpcHandler = Callable[[dict[str, Any]], Awaitable[Any]]


class RpcDispatcher:
    """Routes JSON-RPC 2.0 requests with executor pool isolation and drain semantics."""

    def __init__(self, *, normal_pool_size: int = 8, slow_pool_size: int = 4) -> None:
        self._handlers: dict[str, RpcHandler] = {}
        self._normal_sem = asyncio.Semaphore(normal_pool_size)
        self._slow_sem = asyncio.Semaphore(slow_pool_size)
        self._draining = False

    def register(self, method: str, handler: RpcHandler) -> None:
        self._handlers[method] = handler

    def set_draining(self, draining: bool) -> None:
        self._draining = draining

    @property
    def draining(self) -> bool:
        return self._draining

    async def dispatch(self, request: RpcRequest) -> RpcResponse:
        method = request.method
        if method.startswith(EXCLUDED_PREFIXES):
            return RpcResponse(
                id=request.id,
                error=RpcErrorBody(
                    code=METHOD_NOT_FOUND,
                    message=f"Method not supported in local-only Buddhi: {method}",
                ),
            )

        if self._draining and method not in DRAIN_ALLOWED_METHODS:
            return RpcResponse(
                id=request.id,
                error=RpcErrorBody(
                    code=SERVICE_DRAINING,
                    message="Service is draining",
                    data={"reason": "SERVICE_DRAINING", "retryable": True},
                ),
            )

        handler = self._handlers.get(method)
        if handler is None:
            return RpcResponse(
                id=request.id,
                error=RpcErrorBody(
                    code=METHOD_NOT_FOUND,
                    message=f"Method not found: {method}",
                ),
            )

        sem = self._slow_sem if method in SLOW_METHODS else self._normal_sem
        async with sem:
            try:
                result = await handler(request.params)
                return RpcResponse(id=request.id, result=result)
            except RpcError as exc:
                return RpcResponse(id=request.id, error=exc.to_body())
            except (KeyError, ValueError, TypeError) as exc:
                return RpcResponse(
                    id=request.id,
                    error=RpcErrorBody(code=INVALID_PARAMS, message=str(exc)),
                )
            except Exception as exc:
                return RpcResponse(
                    id=request.id,
                    error=RpcErrorBody(code=INTERNAL_ERROR, message=str(exc)),
                )
