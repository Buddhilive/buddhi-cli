"""EventBus combining durable SQLite event logging with live-only delta fan-out."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from buddhi.storage.repositories import Repositories

LIVE_ONLY_METHODS = frozenset({"item.delta", "terminal.output"})
Broadcaster = Callable[[str, dict[str, Any]], Awaitable[None]]


class EventBus:
    """Publishes durable events to SQLite (for event/replay) and live WS subscribers."""

    def __init__(self, repos: Repositories | None = None) -> None:
        self._repos = repos
        self._broadcasters: list[Broadcaster] = []
        self._lock = asyncio.Lock()

    def register_broadcaster(self, cb: Broadcaster) -> None:
        self._broadcasters.append(cb)

    def unregister_broadcaster(self, cb: Broadcaster) -> None:
        if cb in self._broadcasters:
            self._broadcasters.remove(cb)

    async def emit(
        self,
        method: str,
        params: dict[str, Any],
        *,
        thread_id: str | None = None,
        turn_id: str | None = None,
        project_id: str | None = None,
    ) -> int | None:
        """Emit an event; persist unless it is in LIVE_ONLY_METHODS."""
        seq: int | None = None
        wire_params = dict(params)
        if method not in LIVE_ONLY_METHODS and self._repos is not None:
            record = self._repos.append_event(
                method,
                wire_params,
                thread_id=thread_id,
                turn_id=turn_id,
                project_id=project_id,
            )
            seq = record.seq
            wire_params = {"seq": seq, "event_id": record.event_id, **wire_params}

        async with self._lock:
            targets = list(self._broadcasters)
        for cb in targets:
            try:
                await cb(method, wire_params)
            except Exception:
                # Individual slow/dead clients are managed by WebSocketHub
                continue
        return seq
