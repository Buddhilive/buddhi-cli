"""Loopback-only HTTP/SSE transport for the Capability MCP server."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from buddhi.app_server.auth import AuthManager
from buddhi.app_server.protocol import (
    PARSE_ERROR,
    RpcErrorBody,
    RpcNotification,
    RpcRequest,
    RpcResponse,
)
from buddhi.config import validate_loopback_host
from buddhi.core.container import AppContainer
from buddhi.mcp_server.server import create_mcp_dispatcher


def create_mcp_http_app(
    container: AppContainer,
    *,
    host: str = "127.0.0.1",
    port: int = 7421,
    mode: str = "capability",
    promote_tools: bool = False,
    allow_testserver: bool = False,
    auth_manager: AuthManager | None = None,
) -> tuple[FastAPI, AuthManager]:
    """Build a loopback-only FastAPI app serving JSON-RPC `POST /mcp` and `GET /mcp/sse`."""
    validate_loopback_host(host)
    auth = auth_manager or AuthManager(port=port, allow_testserver=allow_testserver)
    sse_queues: set[asyncio.Queue[RpcNotification]] = set()

    async def broadcast(notif: RpcNotification) -> None:
        for q in list(sse_queues):
            await q.put(notif)

    dispatcher = create_mcp_dispatcher(
        container,
        mode=mode,
        promote_tools=promote_tools,
        session_id=f"mcp-http-{port}",
        notify_cb=broadcast,
    )

    app = FastAPI(title="Buddhi Capability MCP (loopback)", docs_url=None, redoc_url=None)

    def _extract_bearer(request: Request) -> str | None:
        header = request.headers.get("authorization") or ""
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        return None

    @app.middleware("http")
    async def loopback_security_middleware(request: Request, call_next) -> Response:
        host_hdr = request.headers.get("host")
        if not auth.is_valid_host(host_hdr):
            return JSONResponse({"error": "Invalid Host header"}, status_code=403)
        origin_hdr = request.headers.get("origin")
        if not auth.is_valid_origin(origin_hdr):
            return JSONResponse({"error": "Invalid Origin header"}, status_code=403)
        token = _extract_bearer(request)
        if not auth.verify_bearer(token, origin=origin_hdr):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return await call_next(request)

    @app.post("/mcp")
    async def mcp_rpc(request: Request) -> Response:
        raw = await request.body()
        if len(raw) > 1024 * 1024:
            err = RpcResponse(
                id=None,
                error=RpcErrorBody(code=PARSE_ERROR, message="Frame exceeds 1 MiB cap"),
            )
            return JSONResponse(err.to_wire(), status_code=413)
        try:
            req = RpcRequest.model_validate_json(raw)
        except Exception as exc:
            err = RpcResponse(id=None, error=RpcErrorBody(code=PARSE_ERROR, message=str(exc)))
            return JSONResponse(err.to_wire(), status_code=400)
        resp = await dispatcher.dispatch(req)
        if req.id is None:
            return Response(status_code=202)
        return JSONResponse(resp.to_wire())

    @app.get("/mcp/sse")
    async def mcp_sse() -> StreamingResponse:
        queue: asyncio.Queue[RpcNotification] = asyncio.Queue()
        sse_queues.add(queue)

        async def event_stream() -> AsyncIterator[str]:
            try:
                yield "event: ready\ndata: {}\n\n"
                while True:
                    notif = await queue.get()
                    yield f"event: message\ndata: {json.dumps(notif.to_wire())}\n\n"
            finally:
                sse_queues.discard(queue)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return app, auth
