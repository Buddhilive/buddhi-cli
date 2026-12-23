"""FastAPI loopback HTTP/WebSocket daemon and static WebUI server."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from buddhi.app_server.handlers.automation import register_automation_handlers
from buddhi.app_server.handlers.core import register_core_handlers
from buddhi.app_server.handlers.goal import register_goal_handlers
from buddhi.app_server.protocol import PARSE_ERROR, RpcErrorBody, RpcRequest, RpcResponse
from buddhi.config import write_daemon_state
from buddhi.core.container import AppContainer


def resolve_web_static_dir() -> Path | None:
    """Resolve Angular 22 build output: env override -> packaged -> repo dev dist."""
    env_dir = os.environ.get("BUDDHI_WEB_DIST")
    if env_dir:
        candidate = Path(env_dir)
        if (candidate / "index.html").exists():
            return candidate
    packaged = Path(__file__).resolve().parent.parent / "web_static"
    if (packaged / "index.html").exists():
        return packaged
    repo_dist = Path(__file__).resolve().parents[3] / "web-ui" / "dist" / "web-ui" / "browser"
    if (repo_dist / "index.html").exists():
        return repo_dist
    return None


def create_app(container: AppContainer) -> FastAPI:
    register_core_handlers(container)
    register_goal_handlers(container)
    register_automation_handlers(container)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container.start_sync()
        write_daemon_state(
            container.config.daemon_state_path,
            {
                "pid": os.getpid(),
                "host": container.config.daemon_host,
                "port": container.config.daemon_port,
                "local_token": container.auth.local_token,
                "workspace": str(container.workspace),
            },
        )
        await container.start_async()
        yield
        await container.drain_and_shutdown()
        container.config.daemon_state_path.unlink(missing_ok=True)

    app = FastAPI(title="Buddhi Daemon", lifespan=lifespan)

    @app.middleware("http")
    async def loopback_security_middleware(request: Request, call_next: Any) -> Response:
        if not container.auth.is_valid_host(request.headers.get("host")):
            return JSONResponse({"error": "Invalid Host header"}, status_code=421)
        origin = request.headers.get("origin")
        if origin is not None and not container.auth.is_valid_origin(origin):
            return JSONResponse({"error": "Origin not allowed"}, status_code=403)
        response = await call_next(request)
        if origin is not None:
            response.headers["Vary"] = "Origin"
        return response

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "draining" if container.dispatcher.draining else "ok",
            "pid": os.getpid(),
            "litert_healthy": container.litert_manager.is_healthy(timeout_s=0.5),
            "ws_clients": container.ws_hub.client_count,
        }

    @app.post("/auth/ticket")
    async def auth_ticket(request: Request) -> Response:
        auth_header = request.headers.get("authorization", "")
        token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
        if not token or token != container.auth.local_token:
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        ticket = container.auth.issue_ticket()
        return JSONResponse({"ticket": ticket})

    @app.post("/auth/exchange")
    async def auth_exchange(request: Request) -> Response:
        body = await request.json()
        ticket = str(body.get("ticket", ""))
        origin = (
            request.headers.get("origin")
            or f"http://{container.config.daemon_host}:{container.config.daemon_port}"
        )
        session_token = container.auth.exchange_ticket(ticket, origin=origin)
        if session_token is None:
            return JSONResponse({"error": "Invalid or expired ticket"}, status_code=401)
        return JSONResponse({"sessionToken": session_token})

    @app.post("/rpc")
    async def rpc_endpoint(request: Request) -> Response:
        auth_header = request.headers.get("authorization", "")
        token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else None
        origin = request.headers.get("origin")
        if not container.auth.verify_bearer(token, origin=origin):
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        try:
            payload = await request.json()
            rpc_req = RpcRequest.model_validate(payload)
        except Exception as exc:
            err = RpcResponse(id=None, error=RpcErrorBody(code=PARSE_ERROR, message=str(exc)))
            return JSONResponse(err.to_wire(), status_code=400)
        rpc_resp = await container.dispatcher.dispatch(rpc_req)
        return JSONResponse(rpc_resp.to_wire())

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        if not container.auth.is_valid_host(ws.headers.get("host")):
            await ws.close(code=1008, reason="Invalid Host")
            return
        origin = ws.headers.get("origin")
        if origin is not None and not container.auth.is_valid_origin(origin):
            await ws.close(code=1008, reason="Origin rejected")
            return

        raw_proto = ws.headers.get("sec-websocket-protocol", "")
        protocols = [p.strip() for p in raw_proto.split(",") if p.strip()]
        ok, selected = container.auth.verify_ws_subprotocols(protocols, origin=origin)
        if not ok or selected is None:
            await ws.close(code=1008, reason="Auth failed")
            return

        conn = await container.ws_hub.connect(ws)
        if conn is None:
            await ws.close(code=1013, reason="Client cap reached")
            return

        await ws.accept(subprotocol=selected)
        writer_task = asyncio.create_task(container.ws_hub.writer_loop(conn))
        heartbeat_task = asyncio.create_task(container.ws_hub.heartbeat_loop(conn))
        dispatch_tasks: set[asyncio.Task[None]] = set()

        async def _handle_rpc(req: RpcRequest) -> None:
            rpc_resp = await container.dispatcher.dispatch(req)
            if not conn.closed:
                await container.ws_hub.enqueue(conn, json.dumps(rpc_resp.to_wire()))

        try:
            while not conn.closed:
                message = await ws.receive()
                container.ws_hub.mark_activity(conn)
                if message.get("type") == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    await ws.close(code=1003, reason="Binary frames rejected")
                    break
                raw_text = message.get("text")
                if not raw_text:
                    continue
                try:
                    parsed = json.loads(raw_text)
                    if isinstance(parsed, dict) and parsed.get("method") == "client.pong":
                        continue
                    rpc_req = RpcRequest.model_validate(parsed)
                except Exception as exc:
                    err = RpcResponse(
                        id=None, error=RpcErrorBody(code=PARSE_ERROR, message=str(exc))
                    )
                    await container.ws_hub.enqueue(conn, json.dumps(err.to_wire()))
                    continue
                task = asyncio.create_task(_handle_rpc(rpc_req))
                dispatch_tasks.add(task)
                task.add_done_callback(dispatch_tasks.discard)
        except WebSocketDisconnect:
            pass
        finally:
            await container.ws_hub.disconnect(conn)
            for task in list(dispatch_tasks):
                task.cancel()
            if dispatch_tasks:
                await asyncio.gather(*dispatch_tasks, return_exceptions=True)
            writer_task.cancel()
            heartbeat_task.cancel()

    web_dir = resolve_web_static_dir()
    if web_dir is not None:

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str) -> Response:
            candidate = (web_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(web_dir.resolve()):
                return FileResponse(candidate)
            return FileResponse(web_dir / "index.html")

    return app
