"""Debounced filesystem watcher emitting `.agents/` reload notifications."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

ReloadCallback = Callable[[str], Awaitable[None]]
PathsChangedCallback = Callable[[set[Path]], Awaitable[None]]


class AgentsWatcher:
    """Polls mtimes of `.agents/` files and emits debounced reload signals (<500ms)."""

    def __init__(
        self,
        workspace: Path,
        on_change: ReloadCallback,
        *,
        on_paths_changed: PathsChangedCallback | None = None,
        poll_interval_s: float = 0.25,
    ) -> None:
        self.workspace = workspace.resolve()
        self.on_change = on_change
        self.on_paths_changed = on_paths_changed
        self.poll_interval_s = poll_interval_s
        self._task: asyncio.Task[None] | None = None
        self._stopped = False
        self._snapshot: dict[str, float] = {}

    def _collect_snapshot(self) -> dict[str, float]:
        snap: dict[str, float] = {}
        agents_dir = self.workspace / ".agents"
        if agents_dir.exists():
            for path in agents_dir.rglob("*"):
                if path.is_file():
                    try:
                        snap[str(path)] = path.stat().st_mtime
                    except OSError:
                        continue
        agents_md = self.workspace / "AGENTS.md"
        if agents_md.is_file():
            try:
                snap[str(agents_md)] = agents_md.stat().st_mtime
            except OSError:
                pass
        return snap

    def start(self) -> None:
        if self._task is not None:
            return
        self._stopped = False
        self._snapshot = self._collect_snapshot()
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        while not self._stopped:
            await asyncio.sleep(self.poll_interval_s)
            current = self._collect_snapshot()
            if current != self._snapshot:
                changed_paths = {
                    p
                    for p in set(current) | set(self._snapshot)
                    if current.get(p) != self._snapshot.get(p)
                }
                self._snapshot = current
                if self.on_paths_changed is not None:
                    await self.on_paths_changed({Path(p) for p in changed_paths})
                if any("mcp_config.json" in p for p in changed_paths):
                    await self.on_change("mcp.changed")
                elif any("hooks" in p for p in changed_paths):
                    await self.on_change("settings.changed")
                else:
                    await self.on_change("skills.changed")
