"""TUI controller managing waiting animation, goals, turns, and domain event dispatch."""

from __future__ import annotations

from dataclasses import dataclass, field

_SPINNER_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")


@dataclass
class GoalState:
    """Lightweight client-side mirror of the active goal loop."""

    objective: str | None = None
    status: str = "idle"  # "idle" | "running" | "paused" | "completed"
    turns: int = 0

    def label(self) -> str | None:
        if not self.objective:
            return None
        return f"{self.status} ({self.turns})"


@dataclass
class TuiController:
    """Holds non-widget TUI state so `BuddhiTuiApp` stays focused on layout and wiring."""

    active_thread_id: str | None = None
    active_turn_id: str | None = None
    waiting: bool = False
    waiting_label: str = "Thinking..."
    _spinner_index: int = 0
    _stream_chunks: list[str] = field(default_factory=list)
    goal: GoalState = field(default_factory=GoalState)

    def start_waiting(self, label: str = "Thinking...") -> str:
        self.waiting = True
        self.waiting_label = label
        self._spinner_index = 0
        return self.current_waiting_text()

    def tick_spinner(self) -> str:
        if not self.waiting:
            return ""
        self._spinner_index = (self._spinner_index + 1) % len(_SPINNER_FRAMES)
        return self.current_waiting_text()

    def current_waiting_text(self) -> str:
        if not self.waiting:
            return ""
        frame = _SPINNER_FRAMES[self._spinner_index]
        return f"{frame} {self.waiting_label}  (Esc to interrupt)"

    def stop_waiting(self) -> None:
        self.waiting = False
        self.waiting_label = ""

    def record_delta(self, delta: str) -> None:
        if delta:
            self._stream_chunks.append(delta)

    def reset_stream(self) -> str:
        text = "".join(self._stream_chunks)
        self._stream_chunks.clear()
        return text

    def set_goal(self, objective: str, *, status: str = "running") -> None:
        self.goal = GoalState(objective=objective, status=status, turns=0)

    def clear_goal(self) -> None:
        self.goal = GoalState()
