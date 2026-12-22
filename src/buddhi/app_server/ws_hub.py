"""WebSocket client hub enforcing caps, heartbeat, and 1013 backpressure close."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from buddhi.app_server.protocol import RpcNotification


@dataclass
class ClientConnection:
    ws: WebSocket
    outbox: asyncio.Queue[tuple[str, int]] = field(default_factory=asyncio.Queue)
    queued_bytes: int = 0
    closed: bool = False


class WebSocketHub:
    """Manages up to 32 WS clients with bounded outbox queues (close 1013 on overflow)."""

    def __init__(
        self,
        *,
        max_clients: int = 32,
        outbox_max_frames: int = 1024,
        outbox_max_bytes: int = 8 * 1024 * 1024,
        heartbeat_interval_s: float = 30.0,
    ) -> None:
        self.max_clients = max_clients
        self.outbox_max_frames = outbox_max_frames
        self.outbox_max_bytes = outbox_max_bytes
        self.heartbeat_interval_s = heartbeat_interval_s
        self._clients: set[ClientConnection] = set()
        self._lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> ClientConnection | None:
        async with self._lock:
            if len(self._clients) >= self.max_clients:
                return None
            conn = ClientConnection(ws=ws)
            self._clients.add(conn)
            return conn

    async def disconnect(self, conn: ClientConnection) -> None:
        conn.closed = True
        async with self._lock:
            self._clients.discard(conn)

    async def enqueue(self, conn: ClientConnection, payload_text: str) -> bool:
        """Queue a JSON text frame; close with 1013 if outbox bounds are exceeded."""
        size = len(payload_text.encode("utf-8"))
        if (
            conn.outbox.qsize() >= self.outbox_max_frames
            or (conn.queued_bytes + size) > self.outbox_max_bytes
        ):
            conn.closed = True
            try:
                await conn.ws.close(code=1013, reason="Backpressure overflow")
            except Exception:
                pass
            await self.disconnect(conn)
            return False
        conn.queued_bytes += size
        await conn.outbox.put((payload_text, size))
        return True

    async def broadcast(self, method: str, params: dict[str, Any]) -> None:
        text = json.dumps(RpcNotification(method=method, params=params).to_wire())
        async with self._lock:
            targets = list(self._clients)
        for conn in targets:
            if not conn.closed:
                await self.enqueue(conn, text)

    async def writer_loop(self, conn: ClientConnection) -> None:
        while not conn.closed:
            text, size = await conn.outbox.get()
            conn.queued_bytes = max(0, conn.queued_bytes - size)
            try:
                await conn.ws.send_text(text)
            except Exception:
                await self.disconnect(conn)
                return

    @property
    def client_count(self) -> int:
        return len(self._clients)
