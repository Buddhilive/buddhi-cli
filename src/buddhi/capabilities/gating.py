"""Fail-closed state-aware gating engine for capability retrieval and invocation."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import Any

from buddhi.capabilities.models import (
    ALLOWED_PHASES,
    CapabilityNode,
    GateDecision,
    GatePolicy,
    SessionState,
)

# Client-writable keys for capability_state. completed_capabilities, promoted_ids,
# hydrated_ids, last_capability_id, and trust flags are strictly server-authoritative.
CLIENT_WRITABLE_STATE_KEYS: frozenset[str] = frozenset(
    {"phase", "active_files", "token_budget"}
)
SERVER_AUTHORITATIVE_STATE_KEYS: frozenset[str] = frozenset(
    {"completed_capabilities", "hydrated_ids", "promoted_ids", "last_capability_id", "approved"}
)

_ALLOWED_PHASE_SET: frozenset[str] = frozenset(ALLOWED_PHASES)


def normalize_workspace_files(raw_files: list[str], workspace: Path) -> list[str]:
    """Confine active_files paths to workspace root and return POSIX relative paths."""
    ws_real = Path(os.path.realpath(str(workspace)))
    normalized: list[str] = []
    for raw in raw_files:
        if not isinstance(raw, str) or not raw or "\x00" in raw:
            continue
        candidate = Path(raw)
        if candidate.is_absolute():
            resolved = Path(os.path.realpath(str(candidate)))
        else:
            resolved = Path(os.path.realpath(str(ws_real / candidate)))
        if resolved == ws_real or resolved.is_relative_to(ws_real):
            try:
                rel = resolved.relative_to(ws_real).as_posix()
                if rel and rel != ".":
                    normalized.append(rel)
            except ValueError:
                continue
    return sorted(set(normalized))


def match_any_glob(rel_path: str, globs: list[str]) -> bool:
    """Return True if a POSIX relative path matches any glob pattern."""
    norm = rel_path.replace("\\", "/")
    for pattern in globs:
        pat = pattern.replace("\\", "/").lstrip("./")
        if fnmatch.fnmatch(norm, pat):
            return True
        if pat.startswith("**/") and fnmatch.fnmatch(norm, pat[3:]):
            return True
        if "/" not in pat and fnmatch.fnmatch(Path(norm).name, pat):
            return True
    return False


def validate_phase_transition(current_phase: str, target_phase: str) -> tuple[bool, str]:
    """Validate target phase against the allowlisted workflow phases."""
    target = target_phase.strip().lower()
    if target not in _ALLOWED_PHASE_SET:
        return False, f"Invalid phase {target_phase!r}; allowed: {list(ALLOWED_PHASES)}"
    if current_phase == target:
        return True, ""
    return True, ""


def apply_client_state_patch(
    current: SessionState,
    patch: dict[str, Any],
    *,
    workspace: Path,
) -> tuple[SessionState, list[str]]:
    """Apply only client-writable fields to SessionState, returning warnings for ignored keys."""
    warnings: list[str] = []
    updates: dict[str, Any] = {}

    for key in patch:
        if key in SERVER_AUTHORITATIVE_STATE_KEYS:
            warnings.append(
                f"Ignored server-authoritative field {key!r}; cannot be modified by client."
            )
        elif key not in CLIENT_WRITABLE_STATE_KEYS:
            warnings.append(f"Ignored unknown state field {key!r}.")

    if "phase" in patch and patch["phase"] is not None:
        ok, err = validate_phase_transition(current.phase, str(patch["phase"]))
        if not ok:
            raise ValueError(err)
        updates["phase"] = str(patch["phase"]).strip().lower()

    if "active_files" in patch and patch["active_files"] is not None:
        raw_files = patch["active_files"]
        if not isinstance(raw_files, list):
            raise ValueError("active_files must be a list of file paths.")
        updates["active_files"] = normalize_workspace_files(
            [str(f) for f in raw_files], workspace
        )

    if "token_budget" in patch and patch["token_budget"] is not None:
        budget = int(patch["token_budget"])
        if budget < 64 or budget > 32000:
            raise ValueError("token_budget must be between 64 and 32000.")
        updates["token_budget"] = budget

    return current.model_copy(update=updates), warnings


class StateGatingEngine:
    """Evaluates GatePolicy preconditions against live server-authoritative SessionState."""

    def evaluate(
        self,
        node: CapabilityNode,
        state: SessionState | None,
        *,
        for_invocation: bool = False,
    ) -> GateDecision:
        if not node.enabled:
            return GateDecision(
                allowed=False,
                unmet_preconditions=["capability_disabled"],
                reason=f"Capability {node.id!r} is disabled.",
            )
        if node.status != "active":
            return GateDecision(
                allowed=False,
                unmet_preconditions=[f"status:{node.status}"],
                reason=f"Capability {node.id!r} is unavailable (status={node.status}).",
            )

        policy: GatePolicy = node.gate_policy
        unmet: list[str] = []

        if policy.required_phases:
            current_phase = (state.phase if state else "plan").lower()
            allowed_phases = {p.lower() for p in policy.required_phases}
            if current_phase not in allowed_phases:
                unmet.append(
                    f"phase:{current_phase} not in {sorted(allowed_phases)}"
                )

        if policy.required_completed:
            completed = set(state.completed_capabilities) if state else set()
            for req_id in policy.required_completed:
                if req_id not in completed:
                    unmet.append(f"requires_completed:{req_id}")

        if policy.path_globs and state is not None and state.active_files and node.kind != "rule":
            if not any(match_any_glob(af, policy.path_globs) for af in state.active_files):
                unmet.append(f"path_globs:{policy.path_globs}")

        if for_invocation and policy.risk_level == "hard_deny":
            unmet.append("risk_level:hard_deny")

        if for_invocation and policy.access_scope == "system":
            unmet.append("access_scope:system_denied")

        if unmet:
            return GateDecision(
                allowed=False,
                unmet_preconditions=unmet,
                reason=f"Preconditions unmet for {node.name}: {', '.join(unmet)}",
            )

        return GateDecision(allowed=True, unmet_preconditions=[], reason="")
