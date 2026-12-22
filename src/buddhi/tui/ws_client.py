"""Async JSON-RPC 2.0 WebSocket client for the local Buddhi daemon."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from buddhi.daemon.protocol import (
    DEFAULT_DAEMON_HOST,
    DEFAULT_DAEMON_PORT,
    DEFAULT_MAX_TOKEN_BUDGET,
    JSONRPC_VERSION,
    WS_CLOSE_NORMAL,
)

ConnectionState = Literal["connecting", "connected", "reconnecting", "disconnected"]
NotificationCallback = Callable[[str, dict[str, Any]], Awaitable[None] | None]
StateCallback = Callable[[ConnectionState, str], Awaitable[None] | None]
ConnectFn = Callable[[str], Any]


async def _maybe_await(result: Any) -> None:
    if asyncio.iscoroutine(result):
        await result


def _extract_close_code(exc: BaseException) -> int | None:
    code = getattr(exc, "code", None)
    if isinstance(code, int):
        return code
    rcvd = getattr(exc, "rcvd", None)
    if rcvd is not None and isinstance(getattr(rcvd, "code", None), int):
        return int(rcvd.code)
    return None


class DaemonWSClient:
    """Loopback JSON-RPC 2.0 WebSocket client sending UTF-8 text frames only."""

    def __init__(
        self,
        host: str = DEFAULT_DAEMON_HOST,
        port: int = DEFAULT_DAEMON_PORT,
        *,
        on_notification: NotificationCallback | None = None,
        on_state_change: StateCallback | None = None,
        backoff_initial_s: float = 0.5,
        backoff_max_s: float = 15.0,
        connect_fn: ConnectFn | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.url = f"ws://{host}:{port}/ws"
        self.on_notification = on_notification
        self.on_state_change = on_state_change
        self.backoff_initial_s = backoff_initial_s
        self.backoff_max_s = backoff_max_s
        self._connect_fn = connect_fn

        self.state: ConnectionState = "disconnected"
        self.session_id: str | None = None
        self.max_token_budget: int = DEFAULT_MAX_TOKEN_BUDGET
        self.last_seq: int = 0
        self._has_connected_once: bool = False

        self._ws: Any = None
        self._runner_task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[Any]] = {}

    async def _set_state(self, state: ConnectionState, detail: str = "") -> None:
        self.state = state
        if self.on_state_change is not None:
            await _maybe_await(self.on_state_change(state, detail))

    def _fail_pending(self, exc: BaseException) -> None:
        pending = list(self._pending.values())
        self._pending.clear()
        for fut in pending:
            if not fut.done():
                fut.set_exception(exc)

    async def start(self) -> None:
        """Start the background connect/read/reconnect loop."""
        if self._runner_task is not None and not self._runner_task.done():
            return
        self._stop_event = asyncio.Event()
        self._runner_task = asyncio.create_task(self._run_loop())

    async def close(self) -> None:
        """Gracefully stop the client and cancel reconnects."""
        self._stop_event.set()
        ws = self._ws
        self._ws = None
        if ws is not None:
            try:
                await ws.close(code=WS_CLOSE_NORMAL)
            except Exception:  # noqa: BLE001, S110
                pass
        if self._runner_task is not None:
            self._runner_task.cancel()
            await asyncio.gather(self._runner_task, return_exceptions=True)
            self._runner_task = None
        self._fail_pending(ConnectionError("WebSocket client closed"))
        await self._set_state("disconnected", "Closed by user")

    def request_reconnect(self) -> None:
        """Drop the active socket so the loop reconnects immediately."""
        ws = self._ws
        if ws is not None:
            asyncio.create_task(ws.close(code=1001))

    async def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float = 30.0,
    ) -> Any:
        """Send a JSON-RPC 2.0 request as a UTF-8 text frame and await its result."""
        ws = self._ws
        if ws is None:
            raise ConnectionError("Daemon WebSocket is not connected")
        req_id = self._next_id
        self._next_id += 1
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Any] = loop.create_future()
        self._pending[req_id] = fut

        envelope = {
            "jsonrpc": JSONRPC_VERSION,
            "id": req_id,
            "method": method,
            "params": params or {},
        }
        payload = json.dumps(envelope, ensure_ascii=False)
        try:
            await ws.send(payload)
        except BaseException as exc:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.set_exception(exc)
            raise

        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        except asyncio.TimeoutError:
            self._pending.pop(req_id, None)
            raise

    async def _handle_raw_frame(self, raw: str | bytes) -> None:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return

        if "id" in msg and msg["id"] is not None:
            req_id = msg["id"]
            if isinstance(req_id, int) and req_id in self._pending:
                fut = self._pending.pop(req_id)
                if not fut.done():
                    if "error" in msg and msg["error"] is not None:
                        err = msg["error"]
                        message = (
                            err.get("message", "RPC error")
                            if isinstance(err, dict)
                            else str(err)
                        )
                        fut.set_exception(RuntimeError(message))
                    else:
                        fut.set_result(msg.get("result"))
            return

        method = msg.get("method")
        params = msg.get("params", {})
        if method == "server.ping":
            ws = self._ws
            if ws is not None:
                pong = json.dumps(
                    {"jsonrpc": JSONRPC_VERSION, "method": "client.pong", "params": {}}
                )
                try:
                    await ws.send(pong)
                except Exception:  # noqa: BLE001, S110
                    pass
            return

        seq = msg.get("seq")
        if not isinstance(seq, int) and isinstance(params, dict):
            seq = params.get("seq")
        if isinstance(seq, int) and seq > self.last_seq:
            self.last_seq = seq

        if isinstance(method, str) and self.on_notification is not None:
            safe_params = params if isinstance(params, dict) else {}
            await _maybe_await(self.on_notification(method, safe_params))

    async def _replay_missed_events(self) -> None:
        if self.last_seq <= 0:
            return
        try:
            replay = await self.request(
                "event/replay", {"since_seq": self.last_seq, "limit": 200}, timeout=5.0
            )
        except Exception:  # noqa: BLE001
            return
        if not isinstance(replay, dict):
            return
        events = replay.get("events")
        if isinstance(events, list):
            for ev in events:
                if isinstance(ev, dict):
                    await self._handle_raw_frame(json.dumps(ev))

    async def _handshake(self) -> None:
        await self.request(
            "initialize",
            {
                "protocolVersion": "2.0",
                "clientInfo": {"name": "buddhi-tui", "version": "2.0.0"},
            },
        )
        sess = await self.request(
            "session.create", {"max_token_budget": self.max_token_budget}
        )
        if isinstance(sess, dict):
            sid = sess.get("session_id")
            if isinstance(sid, str):
                self.session_id = sid
            budget = sess.get("max_token_budget")
            if isinstance(budget, int):
                self.max_token_budget = budget

    async def _open_socket(self) -> Any:
        if self._connect_fn is not None:
            return self._connect_fn(self.url)
        import websockets  # type: ignore[import-not-found]

        return websockets.connect(self.url)

    async def _run_loop(self) -> None:
        delay = self.backoff_initial_s
        first_attempt = True

        while not self._stop_event.is_set():
            await self._set_state(
                "connecting" if first_attempt else "reconnecting",
                f"Connecting to {self.url}",
            )
            first_attempt = False

            try:
                cm = await self._open_socket()
                async with cm as ws:
                    self._ws = ws
                    reader = asyncio.create_task(self._read_messages(ws))
                    try:
                        await self._handshake()
                        delay = self.backoff_initial_s
                        is_reconnect = self._has_connected_once
                        self._has_connected_once = True
                        await self._set_state(
                            "connected",
                            f"Connected ({self.session_id or 'no-session'})",
                        )
                        if is_reconnect:
                            await self._replay_missed_events()
                        await reader
                    finally:
                        if not reader.done():
                            reader.cancel()
                            await asyncio.gather(reader, return_exceptions=True)

                close_code = getattr(ws, "close_code", None)
                self._ws = None
                self._fail_pending(ConnectionError("WebSocket disconnected"))
                if self._stop_event.is_set() or close_code == WS_CLOSE_NORMAL:
                    await self._set_state(
                        "disconnected",
                        "Daemon closed connection cleanly (1000)",
                    )
                    return
                await self._set_state(
                    "reconnecting",
                    f"Disconnected (code {close_code}); retrying in {delay:.1f}s",
                )
            except asyncio.CancelledError:
                self._ws = None
                self._fail_pending(ConnectionError("WebSocket cancelled"))
                return
            except Exception as exc:  # noqa: BLE001
                self._ws = None
                self._fail_pending(ConnectionError(str(exc)))
                close_code = _extract_close_code(exc)
                if self._stop_event.is_set() or close_code == WS_CLOSE_NORMAL:
                    await self._set_state(
                        "disconnected",
                        "Daemon closed connection cleanly (1000)",
                    )
                    return
                await self._set_state(
                    "reconnecting",
                    f"Daemon unreachable ({exc}); retrying in {delay:.1f}s",
                )

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
                return
            except asyncio.TimeoutError:
                delay = min(delay * 2.0, self.backoff_max_s)

    async def _read_messages(self, ws: Any) -> None:
        async for raw in ws:
            await self._handle_raw_frame(raw)
