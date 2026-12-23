"""Single-line status bar widget showing model, backend, daemon state, theme, and goal."""

from __future__ import annotations

from textual.widgets import Static

_DAEMON_ICONS = {
    "connecting": "◌",
    "ready": "●",
    "error": "✕",
}


class StatusBar(Static):
    """Top status line displaying active LiteRT-LM model, backend, daemon status, and goal."""

    def __init__(
        self,
        *,
        model: str,
        backend: str,
        theme: str,
        daemon_state: str = "connecting",
        daemon_detail: str | None = None,
        goal_state: str | None = None,
        widget_id: str = "status-bar",
    ) -> None:
        self._model = model
        self._backend = backend
        self._theme = theme
        self._daemon_state = daemon_state
        self._daemon_detail = daemon_detail
        self._goal_state = goal_state
        super().__init__(self._format(), id=widget_id)
        self._sync_state_class()

    def _sync_state_class(self) -> None:
        for state in ("ready", "connecting", "error"):
            self.remove_class(f"state-{state}")
        norm = self._daemon_state if self._daemon_state in _DAEMON_ICONS else "connecting"
        self.add_class(f"state-{norm}")

    def _format(self) -> str:
        icon = _DAEMON_ICONS.get(self._daemon_state, "◌")
        daemon_label = f"{icon} {self._daemon_state}"
        if self._daemon_detail and self._daemon_state == "error":
            daemon_label = f"{daemon_label}: {self._daemon_detail}"
        parts = [
            "Buddhi",
            daemon_label,
            f"model:{self._model}",
            f"backend:{self._backend}",
            f"theme:{self._theme}",
        ]
        if self._goal_state:
            parts.append(f"goal:{self._goal_state}")
        return "  |  ".join(parts)

    def update_state(
        self,
        *,
        model: str | None = None,
        backend: str | None = None,
        theme: str | None = None,
        daemon_state: str | None = None,
        daemon_detail: str | None = None,
        goal_state: str | None = None,
    ) -> None:
        if model is not None:
            self._model = model
        if backend is not None:
            self._backend = backend
        if theme is not None:
            self._theme = theme
        if daemon_state is not None:
            self._daemon_state = daemon_state
            self._daemon_detail = daemon_detail
        elif daemon_detail is not None:
            self._daemon_detail = daemon_detail
        if goal_state is not None:
            self._goal_state = goal_state
        self._sync_state_class()
        self.update(self._format())
