"""Async loopback WebSocket JSON-RPC 2.0 client with event/replay reconnect (T033)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import websockets
from websockets.asyncio.client import ClientConnection

from buddhi.config import BuddhiConfig, read_daemon_state

EventHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


class TuiRpcBridge:
    """Connects the Textual TUI to the local Buddhi daemon over loopback WebSocket."""

    def __init__(
        self,
        cfg: BuddhiConfig,
        on_event: EventHandler | None = None,
    ) -> None:
        self.cfg = cfg
        self.on_event = on_event
        self.ws_url = f"ws://{cfg.daemon_host}:{cfg.daemon_port}/ws"
        self.last_seq = 0
        self.connected = False
        self.last_error: str | None = None
        self._ws: ClientConnection | None = None
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._reader_task: asyncio.Task[None] | None = None
        self._closed = False

    def _load_token(self) -> str | None:
        state = read_daemon_state(self.cfg.daemon_state_path)
        if not state:
            return None
        tok = state.get("local_token")
        return str(tok) if tok else None

    async def connect(self) -> bool:
        token = self._load_token()
        if not token:
            self.connected = False
            self.last_error = "Missing daemon token (daemon may not be running)"
            return False
        try:
            self._ws = await websockets.connect(
                self.ws_url,
                subprotocols=[
                    websockets.Subprotocol("buddhi.rpc"),
                    websockets.Subprotocol(f"buddhi.session.{token}"),
                ],
                open_timeout=2.0,
            )
            self.connected = True
            self.last_error = None
            self._reader_task = asyncio.create_task(self._read_loop())
            if self.last_seq > 0:
                await self._replay_missed_events()
            return True
        except Exception as exc:
            self.connected = False
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._ws = None
            return False

    async def connect_with_status(self) -> tuple[bool, str | None]:
        ok = await self.connect()
        return ok, self.last_error

    async def close(self) -> None:
        self._closed = True
        self.connected = False
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            self._reader_task = None
        if self._ws is not None:
            await self._ws.close()
            self._ws = None
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError("RPC bridge closed"))
        self._pending.clear()

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout_s: float = 30.0,
    ) -> Any:
        if self._ws is None or not self.connected:
            raise ConnectionError("Not connected to Buddhi daemon")
        req_id = self._next_id
        self._next_id += 1
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()
        self._pending[req_id] = fut
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        await self._ws.send(json.dumps(payload))
        return await asyncio.wait_for(fut, timeout=timeout_s)

    async def _replay_missed_events(self) -> None:
        try:
            res = await self.call("event/replay", {"after_seq": self.last_seq})
            if not isinstance(res, dict):
                return
            if res.get("gap_detected") and self.on_event is not None:
                await self.on_event("replay.gap", {"after_seq": self.last_seq})
            for ev in res.get("events") or []:
                if not isinstance(ev, dict):
                    continue
                seq = ev.get("seq")
                if isinstance(seq, int):
                    self.last_seq = max(self.last_seq, seq)
                method = ev.get("method")
                params = dict(ev.get("params") or {})
                if isinstance(seq, int):
                    params["seq"] = seq
                if isinstance(method, str) and self.on_event is not None:
                    await self.on_event(method, params)
        except Exception:
            pass

    async def _read_loop(self) -> None:
        assert self._ws is not None
        try:
            async for raw in self._ws:
                if not isinstance(raw, str):
                    continue
                data = json.loads(raw)
                req_id = data.get("id")
                if isinstance(req_id, int) and req_id in self._pending:
                    fut = self._pending.pop(req_id)
                    if not fut.done():
                        if "error" in data and data["error"] is not None:
                            err = data["error"]
                            fut.set_exception(
                                RuntimeError(f"RPC error {err.get('code')}: {err.get('message')}")
                            )
                        else:
                            fut.set_result(data.get("result"))
                elif isinstance(data.get("method"), str):
                    if data["method"] == "server.ping":
                        await self._ws.send(
                            json.dumps({"jsonrpc": "2.0", "method": "client.pong", "params": {}})
                        )
                        continue
                    params = data.get("params") or {}
                    seq = params.get("seq")
                    if isinstance(seq, int):
                        self.last_seq = max(self.last_seq, seq)
                    if self.on_event is not None:
                        await self.on_event(data["method"], params)
        except Exception:
            self.connected = False
            if not self._closed:
                await asyncio.sleep(0.5)
                await self.connect()
