"""Status bar widget showing model, GPU/CPU backend, theme, and goal state (T034)."""

from __future__ import annotations

from textual.widgets import Static


class StatusBar(Static):
    """Top status line displaying active LiteRT-LM model, backend, theme, and goal."""

    def __init__(
        self,
        *,
        model: str,
        backend: str,
        theme: str,
        goal_state: str | None = None,
        widget_id: str = "status-bar",
    ) -> None:
        self._model = model
        self._backend = backend
        self._theme = theme
        self._goal_state = goal_state
        super().__init__(self._format(), id=widget_id)

    def _format(self) -> str:
        parts = [
            f"Model: {self._model}",
            f"Backend: {self._backend}",
            f"Theme: {self._theme}",
        ]
        if self._goal_state:
            parts.append(f"Goal: {self._goal_state}")
        return " | ".join(parts)

    def update_state(
        self,
        *,
        model: str | None = None,
        backend: str | None = None,
        theme: str | None = None,
        goal_state: str | None = None,
    ) -> None:
        if model is not None:
            self._model = model
        if backend is not None:
            self._backend = backend
        if theme is not None:
            self._theme = theme
        if goal_state is not None:
            self._goal_state = goal_state
        self.update(self._format())
