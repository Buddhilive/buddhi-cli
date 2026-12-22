"""FastAPI HTTP + WebSocket JSON-RPC 2.0 daemon bound strictly to loopback."""

from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
import re
import tempfile
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import (  # type: ignore[import-not-found]
    FastAPI,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware  # type: ignore[import-not-found]
from fastapi.responses import JSONResponse  # type: ignore[import-not-found]

from buddhi import __version__
from buddhi.core.db import CoreDatabase
from buddhi.core.errors import CoreError
from buddhi.core.graph_sync import (
    GraphSyncError,
    sync_capabilities_to_core,
    sync_code_graph_to_core,
)
from buddhi.daemon.litert_adapter import ModelAdapter
from buddhi.daemon.protocol import (
    DEFAULT_DAEMON_HOST,
    DEFAULT_DAEMON_PORT,
    ERR_INVALID_REQUEST,
    ERR_PARSE,
    MAX_INBOX_BYTES,
    MAX_OUTBOX_BYTES,
    MAX_OUTBOX_FRAMES,
    MAX_WS_CLIENTS,
    WS_CLOSE_GOING_AWAY,
    WS_CLOSE_NORMAL,
    WS_CLOSE_TRY_AGAIN_LATER,
    WS_CLOSE_UNSUPPORTED_DATA,
    WS_HEARTBEAT_INTERVAL_S,
    WS_HEARTBEAT_TIMEOUT_S,
    DaemonDescriptor,
    JsonRpcRequest,
    error_response,
)
from buddhi.daemon.session_manager import ClientConnection, SessionManager

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})


def daemon_descriptor_path(workspace: Path) -> Path:
    return workspace.resolve() / ".buddhi" / "daemon.json"


def write_daemon_descriptor(workspace: Path, descriptor: DaemonDescriptor) -> Path:
    """Atomically write ``.buddhi/daemon.json``."""
    path = daemon_descriptor_path(workspace)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=".daemon-tmp-")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(descriptor.to_dict(), fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def read_daemon_descriptor(workspace: Path) -> DaemonDescriptor | None:
    path = daemon_descriptor_path(workspace)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return DaemonDescriptor.from_dict(raw)
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return None
    return None


def remove_daemon_descriptor(workspace: Path) -> None:
    daemon_descriptor_path(workspace).unlink(missing_ok=True)


def _is_allowed_host(host_header: str | None) -> bool:
    if not host_header:
        return True
    host_only = host_header.split(":", 1)[0].strip().lower()
    return host_only in LOOPBACK_HOSTS or host_only == "testserver"


ALLOWED_ORIGIN_REGEX = (
    r"^(https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?|tauri://localhost)$"
)
_ALLOWED_ORIGIN_RE = re.compile(ALLOWED_ORIGIN_REGEX, re.IGNORECASE)


def _is_allowed_origin(origin_header: str | None) -> bool:
    if not origin_header:
        return True
    return bool(_ALLOWED_ORIGIN_RE.match(origin_header.strip()))


def create_app(
    workspace: Path,
    *,
    db: CoreDatabase | None = None,
    adapter: ModelAdapter | None = None,
    host: str = DEFAULT_DAEMON_HOST,
    port: int = DEFAULT_DAEMON_PORT,
    max_clients: int = MAX_WS_CLIENTS,
    max_outbox_frames: int = MAX_OUTBOX_FRAMES,
    max_outbox_bytes: int = MAX_OUTBOX_BYTES,
    heartbeat_interval_s: float = WS_HEARTBEAT_INTERVAL_S,
    heartbeat_timeout_s: float = WS_HEARTBEAT_TIMEOUT_S,
    write_descriptor: bool = True,
    verify_timeout: float = 120.0,
) -> FastAPI:
    """Create the loopback-only FastAPI HTTP/WebSocket JSON-RPC 2.0 daemon app."""
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"Daemon must bind strictly to loopback (127.0.0.1/localhost), got {host!r}"
        )

    ws_root = workspace.resolve()
    instance_id = uuid.uuid4().hex
    manager = SessionManager(
        ws_root,
        db=db,
        adapter=adapter,
        instance_id=instance_id,
        max_clients=max_clients,
        max_outbox_frames=max_outbox_frames,
        max_outbox_bytes=max_outbox_bytes,
        verify_timeout=verify_timeout,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        def _sync_startup_graph() -> None:
            tree_db = ws_root / ".buddhi" / "graphs" / "tree-graph.db"
            try:
                if tree_db.is_file():
                    sync_code_graph_to_core(
                        ws_root, db=manager.db, include_capabilities=True
                    )
                else:
                    sync_capabilities_to_core(ws_root, manager.db)
            except (GraphSyncError, CoreError, OSError) as exc:
                logging.getLogger(__name__).warning(
                    "Daemon startup graph sync failed: %s", exc
                )

        await asyncio.to_thread(_sync_startup_graph)
        if write_descriptor:
            descriptor = DaemonDescriptor(
                pid=os.getpid(),
                host=host,
                port=port,
                workspace=str(ws_root),
                instance_id=instance_id,
                started_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
            write_daemon_descriptor(ws_root, descriptor)
        try:
            yield
        finally:
            await manager.close()
            if write_descriptor:
                current = read_daemon_descriptor(ws_root)
                if current is not None and current.instance_id == instance_id:
                    remove_daemon_descriptor(ws_root)

    app = FastAPI(title="buddhi-daemon", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=ALLOWED_ORIGIN_REGEX,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        allow_credentials=False,
    )
    app.state.session_manager = manager

    @app.get("/health")
    async def health(request: Request) -> JSONResponse:
        if not _is_allowed_host(request.headers.get("host")):
            return JSONResponse({"error": "Invalid Host header"}, status_code=403)
        return JSONResponse(manager._health_sync())

    @app.post("/rpc")
    @app.post("/")
    async def rpc_endpoint(request: Request) -> JSONResponse:
        if not _is_allowed_host(request.headers.get("host")):
            return JSONResponse(
                error_response(
                    None, ERR_INVALID_REQUEST, "Forbidden Host header"
                ).to_dict(),
                status_code=403,
            )
        if not _is_allowed_origin(request.headers.get("origin")):
            return JSONResponse(
                error_response(
                    None, ERR_INVALID_REQUEST, "Forbidden Origin header"
                ).to_dict(),
                status_code=403,
            )
        raw_body = await request.body()
        if len(raw_body) > MAX_INBOX_BYTES:
            return JSONResponse(
                error_response(
                    None, ERR_INVALID_REQUEST, "Request body exceeds 4 MiB limit"
                ).to_dict(),
                status_code=413,
            )
        try:
            parsed: Any = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JSONResponse(
                error_response(None, ERR_PARSE, "Invalid JSON").to_dict(),
                status_code=400,
            )
        try:
            rpc_req = JsonRpcRequest.from_dict(parsed)
        except (ValueError, TypeError) as exc:
            req_id = parsed.get("id") if isinstance(parsed, dict) else None
            return JSONResponse(
                error_response(req_id, ERR_INVALID_REQUEST, str(exc)).to_dict(),
                status_code=400,
            )
        resp = await manager.handle_request(rpc_req)
        return JSONResponse(resp.to_dict())

    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket) -> None:
        if not _is_allowed_host(
            websocket.headers.get("host")
        ) or not _is_allowed_origin(websocket.headers.get("origin")):
            await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
            return

        client = manager.register_client()
        if client is None:
            await websocket.accept()
            await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
            return

        await websocket.accept()
        writer_task = asyncio.create_task(
            _ws_writer(websocket, client, heartbeat_interval_s, heartbeat_timeout_s)
        )
        try:
            while not client.closed:
                message = await websocket.receive()
                client.mark_activity()
                if message.get("type") == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    client.closed = True
                    client.close_code = WS_CLOSE_UNSUPPORTED_DATA
                    await websocket.close(code=WS_CLOSE_UNSUPPORTED_DATA)
                    break
                text = message.get("text")
                if text is None:
                    continue
                if len(text.encode("utf-8")) > MAX_INBOX_BYTES:
                    client.closed = True
                    client.close_code = WS_CLOSE_TRY_AGAIN_LATER
                    await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
                    break
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    client.enqueue(
                        json.dumps(
                            error_response(None, ERR_PARSE, "Invalid JSON").to_dict()
                        )
                    )
                    continue
                # Lightweight client pong notification acknowledges server.ping.
                if (
                    isinstance(parsed, dict)
                    and "id" not in parsed
                    and parsed.get("method") == "client.pong"
                ):
                    client.pong_event.set()
                    continue
                try:
                    rpc_req = JsonRpcRequest.from_dict(parsed)
                except (ValueError, TypeError) as exc:
                    req_id = parsed.get("id") if isinstance(parsed, dict) else None
                    client.enqueue(
                        json.dumps(
                            error_response(
                                req_id, ERR_INVALID_REQUEST, str(exc)
                            ).to_dict()
                        )
                    )
                    continue

                resp = await manager.handle_request(rpc_req)
                if not client.enqueue(json.dumps(resp.to_dict(), ensure_ascii=False)):
                    await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
                    break
                if manager.draining and rpc_req.method == "shutdown":
                    await asyncio.sleep(0)
                    await websocket.close(code=WS_CLOSE_GOING_AWAY)
                    break
        except WebSocketDisconnect:
            pass
        finally:
            client.closed = True
            writer_task.cancel()
            await asyncio.gather(writer_task, return_exceptions=True)
            manager.unregister_client(client.client_id)

    return app


async def _ws_writer(
    websocket: WebSocket,
    client: ClientConnection,
    heartbeat_interval_s: float,
    heartbeat_timeout_s: float = WS_HEARTBEAT_TIMEOUT_S,
) -> None:
    try:
        while True:
            try:
                payload = await asyncio.wait_for(
                    client.queue.get(), timeout=heartbeat_interval_s
                )
            except asyncio.TimeoutError:
                if client.closed:
                    await websocket.close(code=client.close_code)
                    return
                # Send JSON-RPC ping notification and require client activity/pong.
                client.pong_event.clear()
                ping_payload = json.dumps(
                    {"jsonrpc": "2.0", "method": "server.ping", "params": {}}
                )
                await websocket.send_text(ping_payload)
                try:
                    await asyncio.wait_for(
                        client.pong_event.wait(), timeout=heartbeat_timeout_s
                    )
                except asyncio.TimeoutError:
                    client.closed = True
                    client.close_code = WS_CLOSE_GOING_AWAY
                    await websocket.close(code=WS_CLOSE_GOING_AWAY)
                    return
                continue
            await websocket.send_text(payload)
            client.mark_sent(payload)
            if client.overflowed:
                await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
                return
            if client.closed and client.queue.empty():
                await websocket.close(code=client.close_code)
                return
    except (WebSocketDisconnect, RuntimeError):
        return
    except asyncio.CancelledError:
        try:
            if client.overflowed:
                await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
            elif client.closed:
                await websocket.close(code=client.close_code or WS_CLOSE_NORMAL)
        except Exception:  # noqa: BLE001, S110
            pass
        raise


def run_daemon(
    workspace: Path,
    *,
    host: str = DEFAULT_DAEMON_HOST,
    port: int = DEFAULT_DAEMON_PORT,
) -> None:
    """Start the local daemon server with Uvicorn (strictly bound to loopback)."""
    import uvicorn

    app = create_app(workspace, host=host, port=port)
    manager: SessionManager = app.state.session_manager
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    server = uvicorn.Server(config)

    async def _serve() -> None:
        async def _watch_shutdown() -> None:
            await manager.shutdown_requested.wait()
            server.should_exit = True

        watcher = asyncio.create_task(_watch_shutdown())
        try:
            await server.serve()
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)

    asyncio.run(_serve())
