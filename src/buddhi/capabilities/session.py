"""Session-scoped ExecutionState manager backed by SQLite."""

from __future__ import annotations

from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import normalize_phase
from buddhi.core.models import ExecutionState


class SessionTracker:
    """Tracks active repo, workflow phase, touched files, loaded capabilities, and outcomes."""

    def __init__(self, store: CapabilityStore, session_id: str = "default") -> None:
        self.store = store
        self.session_id = session_id

    def get(self, repo_id: str | None = None) -> ExecutionState:
        state = self.store.load_execution_state(self.session_id)
        if repo_id and not state.repo_id:
            state.repo_id = repo_id
        return state

    def update(
        self,
        *,
        repo_id: str | None = None,
        phase: str | None = None,
        active_files: list[str] | None = None,
        loaded_ids: list[str] | None = None,
        last_outcome: str | None = None,
        reset: bool = False,
    ) -> ExecutionState:
        state = (
            ExecutionState(session_id=self.session_id, repo_id=repo_id)
            if reset
            else self.get(repo_id=repo_id)
        )
        if repo_id is not None:
            state.repo_id = repo_id
        if phase is not None:
            state.phase = normalize_phase(phase)
        if active_files is not None:
            state.active_files = [f.replace("\\", "/") for f in active_files]
        if loaded_ids is not None:
            merged = list(dict.fromkeys([*loaded_ids, *state.loaded_ids]))
            state.loaded_ids = merged[:64]
        if last_outcome is not None:
            state.recent_outcomes.append(last_outcome.strip().lower())
            state.recent_outcomes = state.recent_outcomes[-16:]
        self.store.save_execution_state(state)
        return state

    def record_loaded(self, cap_ids: list[str], repo_id: str | None = None) -> ExecutionState:
        """Record newly loaded capability IDs at the front (most-recent-first)."""
        if not cap_ids:
            return self.get(repo_id=repo_id)
        return self.update(repo_id=repo_id, loaded_ids=cap_ids)
