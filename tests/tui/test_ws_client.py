"""Unit tests for ``DaemonWSClient`` framing, close codes, and reconnect behavior."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from buddhi.tui.ws_client import ConnectionState, DaemonWSClient


class _FakeWS:
    def __init__(
        self,
        incoming: list[str],
        *,
        close_code: int = 1000,
        auto_reply: bool = True,
    ) -> None:
        self._incoming = asyncio.Queue[str | None]()
        for item in incoming:
            self._incoming.put_nowait(item)
        self.sent: list[Any] = []
        self.close_code = close_code
        self.auto_reply = auto_reply
        self.closed = False
        self._close_after_handshake = False

    async def __aenter__(self):  # type: ignore[no-untyped-def]
        return self

    async def __aexit__(self, *args: object) -> None:
        self.closed = True

    async def send(self, data: Any) -> None:
        assert isinstance(data, str), "Must send UTF-8 text frames only"
        self.sent.append(data)
        if self.auto_reply:
            req = json.loads(data)
            method = req.get("method")
            if method == "initialize":
                result: dict[str, Any] = {"protocolVersion": "2.0"}
            elif method == "session.create":
                result = {"session_id": "sess:test123", "max_token_budget": 8000}
            else:
                result = {"ok": True}
            self._incoming.put_nowait(
                json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result})
            )
            if method == "session.create" and self._close_after_handshake:
                self._incoming.put_nowait(None)

    async def close(self, code: int = 1000) -> None:
        self.close_code = code
        self.closed = True
        self._incoming.put_nowait(None)

    def __aiter__(self) -> _FakeWS:
        return self

    async def __anext__(self) -> str:
        item = await self._incoming.get()
        if item is None:
            raise StopAsyncIteration
        return item


def test_normal_close_1000_stops_without_reconnect() -> None:
    async def _run() -> None:
        states: list[ConnectionState] = []
        notifications: list[tuple[str, dict[str, Any]]] = []
        attempts = 0

        def _connect(_url: str) -> _FakeWS:
            nonlocal attempts
            attempts += 1
            ws = _FakeWS(
                [
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "method": "task.stream",
                            "params": {
                                "task_id": "t1",
                                "phase": "context",
                                "token_usage": 1200,
                                "log_line": "hello",
                            },
                        }
                    )
                ],
                close_code=1000,
            )
            ws._close_after_handshake = True
            return ws

        client = DaemonWSClient(
            on_notification=lambda m, p: notifications.append((m, p)),
            on_state_change=lambda s, _d: states.append(s),
            connect_fn=_connect,
            backoff_initial_s=0.01,
        )
        await client.start()
        await asyncio.sleep(0.1)
        await client.close()

        assert attempts == 1
        assert "connected" in states
        assert states[-1] == "disconnected"
        assert client.session_id == "sess:test123"
        assert len(notifications) == 1
        assert notifications[0][0] == "task.stream"

    asyncio.run(_run())


def test_transient_close_1001_and_1013_reconnect() -> None:
    async def _run() -> None:
        states: list[ConnectionState] = []
        attempts = 0
        codes = [1001, 1013, 1000]

        def _connect(_url: str) -> _FakeWS:
            nonlocal attempts
            code = codes[min(attempts, len(codes) - 1)]
            attempts += 1
            ws = _FakeWS([], close_code=code)
            ws._close_after_handshake = True
            return ws

        client = DaemonWSClient(
            on_state_change=lambda s, _d: states.append(s),
            connect_fn=_connect,
            backoff_initial_s=0.01,
            backoff_max_s=0.02,
        )
        await client.start()
        for _ in range(50):
            if attempts >= 3 and states and states[-1] == "disconnected":
                break
            await asyncio.sleep(0.02)
        await client.close()

        assert attempts == 3
        assert "reconnecting" in states
        assert states.count("connected") == 3

    asyncio.run(_run())
