"""Tool Attention state-gating evaluator."""

from __future__ import annotations

import fnmatch
from pathlib import PurePosixPath

from buddhi.core.config import normalize_phase
from buddhi.core.models import CapabilityNode, ExecutionState


def _matches_any_glob(files: list[str], globs: list[str]) -> bool:
    for file_path in files:
        norm = file_path.replace("\\", "/")
        posix = PurePosixPath(norm)
        for pattern in globs:
            pat = pattern.replace("\\", "/")
            if fnmatch.fnmatch(norm, pat) or posix.match(pat):
                return True
    return False


def evaluate_state_gate(
    node: CapabilityNode,
    state: ExecutionState,
) -> tuple[bool, str | None]:
    """Evaluate a capability's state preconditions against the active ExecutionState.

    Returns `(passed, gate_reason)`. `gate_reason` is None when passed.
    """
    pre = node.preconditions
    active_phase = normalize_phase(state.phase)

    if pre.required_phases:
        req = {p for p in (normalize_phase(x) for x in pre.required_phases) if p is not None}
        if active_phase is None or active_phase not in req:
            return False, f"requires phase in {sorted(req)} (active: {active_phase or 'none'})"

    if pre.excluded_phases and active_phase is not None:
        excl = {p for p in (normalize_phase(x) for x in pre.excluded_phases) if p is not None}
        if active_phase in excl:
            return False, f"excluded in phase {active_phase!r}"

    if pre.file_globs:
        if not state.active_files or not _matches_any_glob(state.active_files, pre.file_globs):
            return False, f"requires active file matching {pre.file_globs}"

    if pre.required_prereqs:
        loaded = set(state.loaded_ids)
        missing = [p for p in pre.required_prereqs if p not in loaded]
        if missing:
            return False, f"missing prerequisite(s): {', '.join(missing)}"

    return True, None
