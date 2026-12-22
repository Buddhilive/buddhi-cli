"""Risk evaluator and human-in-the-loop ApprovalService."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from enum import StrEnum
from pathlib import Path
from typing import Any

from buddhi.config import get_buddhi_home
from buddhi.core.event_bus import EventBus
from buddhi.storage.repositories import Repositories


class RiskLevel(StrEnum):
    READ_ONLY = "read_only"
    MUTATING_WORKSPACE = "mutating_workspace"
    HIGH_RISK = "high_risk"
    HARD_DENY = "hard_deny"


_HARD_DENY_PATTERNS = [
    re.compile(r"\brm\s+-rf\s+(/|~|\$HOME)(\s|$)", re.IGNORECASE),
    re.compile(r"\b(mkfs|diskpart|format-volume|clear-disk)\b", re.IGNORECASE),
]
_HIGH_RISK_SHELL_PATTERNS = [
    re.compile(
        r"(&&|\|\||;|\||\$\(|`|invoke-expression|-encodedcommand|\bcurl\b|\bwget\b|\breg\s+delete\b)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(remove-item\s+.*-recurse|rd\s+/s|del\s+/f\s+/s)\b", re.IGNORECASE),
]
_PROTECTED_SEGMENTS = (
    ".agents/hooks.json",
    ".agents/hooks/",
    ".agents/mcp_config.json",
    ".git/hooks/",
    ".git/config",
)
_READ_ONLY_TOOLS = frozenset(
    {"read_file", "list_dir", "search_files", "git_status", "git_diff", "git_log"}
)


def args_digest(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ApprovalService:
    """Evaluates tool risk tiers and manages pending approval decisions."""

    def __init__(
        self,
        repos: Repositories,
        event_bus: EventBus | None = None,
        *,
        non_tty: bool = False,
    ) -> None:
        self.repos = repos
        self.event_bus = event_bus
        self.non_tty = non_tty
        self._pending: dict[
            str, tuple[asyncio.Future[tuple[bool, str]], str | None, str | None, str]
        ] = {}
        self._session_allows: set[tuple[str, str]] = set()

    @staticmethod
    def _resolve_target(raw_path: Any, workspace: Path) -> Path:
        candidate = Path(str(raw_path))
        if not candidate.is_absolute():
            candidate = workspace / candidate
        return Path(os.path.realpath(str(candidate)))

    def classify_risk(
        self,
        tool_name: str,
        args: dict[str, Any],
        workspace: Path,
        *,
        read_only_hint: bool | None = None,
        destructive_hint: bool | None = None,
        explicit_risk_level: str | None = None,
    ) -> RiskLevel:
        if explicit_risk_level in {r.value for r in RiskLevel}:
            level = RiskLevel(explicit_risk_level)
            if level != RiskLevel.READ_ONLY:
                return level
            raw_path = args.get("path")
            if raw_path:
                target_path = self._resolve_target(raw_path, workspace)
                target_str = str(target_path).replace("\\", "/")
                ws_str = os.path.realpath(str(workspace)).replace("\\", "/")
                buddhi_str = os.path.realpath(str(get_buddhi_home())).replace("\\", "/")
                if (
                    target_str.startswith(buddhi_str)
                    or any(seg in target_str for seg in _PROTECTED_SEGMENTS)
                    or not target_path.is_relative_to(Path(ws_str))
                ):
                    return RiskLevel.HIGH_RISK
            return level
        if destructive_hint is True:
            return RiskLevel.HIGH_RISK
        if read_only_hint is True and tool_name.startswith("mcp__"):
            raw_path = args.get("path")
            if raw_path:
                target = self._resolve_target(raw_path, workspace)
                ws = Path(os.path.realpath(str(workspace)))
                if not target.is_relative_to(ws):
                    return RiskLevel.HIGH_RISK
            return RiskLevel.READ_ONLY
        if tool_name in _READ_ONLY_TOOLS:
            raw_path = args.get("path")
            if raw_path:
                target = self._resolve_target(raw_path, workspace)
                ws = Path(os.path.realpath(str(workspace)))
                if not target.is_relative_to(ws):
                    return RiskLevel.HIGH_RISK
            return RiskLevel.READ_ONLY

        if tool_name in {"shell", "terminal_exec", "run_command"}:
            cmd = str(args.get("command", ""))
            for pat in _HARD_DENY_PATTERNS:
                if pat.search(cmd):
                    return RiskLevel.HARD_DENY
            for pat in _HIGH_RISK_SHELL_PATTERNS:
                if pat.search(cmd):
                    return RiskLevel.HIGH_RISK
            return RiskLevel.MUTATING_WORKSPACE

        raw_path = args.get("path")
        if raw_path:
            target_path = self._resolve_target(raw_path, workspace)
            target_str = str(target_path).replace("\\", "/")
            ws_str = os.path.realpath(str(workspace)).replace("\\", "/")
            buddhi_str = os.path.realpath(str(get_buddhi_home())).replace("\\", "/")
            if target_str.startswith(buddhi_str):
                return RiskLevel.HIGH_RISK
            if any(seg in target_str for seg in _PROTECTED_SEGMENTS):
                return RiskLevel.HIGH_RISK
            if not target_path.is_relative_to(Path(ws_str)):
                return RiskLevel.HIGH_RISK

        return RiskLevel.MUTATING_WORKSPACE

    async def request_approval(
        self,
        *,
        thread_id: str,
        turn_id: str | None,
        call_id: str | None,
        tool_name: str,
        args: dict[str, Any],
        workspace: Path,
        timeout_s: float = 300.0,
        read_only_hint: bool | None = None,
        destructive_hint: bool | None = None,
        explicit_risk_level: str | None = None,
    ) -> tuple[bool, str]:
        risk = self.classify_risk(
            tool_name,
            args,
            workspace,
            read_only_hint=read_only_hint,
            destructive_hint=destructive_hint,
            explicit_risk_level=explicit_risk_level,
        )
        if risk == RiskLevel.READ_ONLY:
            return True, "read_only"
        if risk == RiskLevel.HARD_DENY:
            return False, f"Tool call {tool_name} blocked by hard_deny safety rule."
        if risk == RiskLevel.MUTATING_WORKSPACE and (thread_id, tool_name) in self._session_allows:
            return True, "approved_session"

        summary = f"{tool_name} ({json.dumps(args)[:180]})"
        record = self.repos.create_approval(
            thread_id=thread_id,
            turn_id=turn_id,
            call_id=call_id,
            tool_name=tool_name,
            risk_level=risk.value,
            args_summary=summary,
            args=args,
        )

        if self.non_tty:
            self.repos.resolve_approval(
                record.id,
                status="auto_denied",
                decided_by="non_tty",
                reason="Interactive approval required in non-TTY mode.",
            )
            return (
                False,
                f"Auto-denied {tool_name} in non-TTY mode. Re-run interactively or approve policy.",
            )

        loop = asyncio.get_running_loop()
        future: asyncio.Future[tuple[bool, str]] = loop.create_future()
        digest = args_digest(args)
        self._pending[record.id] = (future, turn_id, call_id, digest)

        if self.event_bus is not None:
            await self.event_bus.emit(
                "approval.requested",
                {
                    "approval_id": record.id,
                    "thread_id": thread_id,
                    "turn_id": turn_id,
                    "call_id": call_id,
                    "tool_name": tool_name,
                    "risk_level": risk.value,
                    "args_summary": summary,
                    "args_hash": digest,
                },
                thread_id=thread_id,
                turn_id=turn_id,
            )

        try:
            return await asyncio.wait_for(future, timeout=timeout_s)
        except TimeoutError:
            self._pending.pop(record.id, None)
            self.repos.resolve_approval(
                record.id, status="expired", decided_by="policy", reason="Timed out"
            )
            return False, "Approval request timed out."

    async def respond(
        self,
        approval_id: str,
        decision: str,
        *,
        reason: str | None = None,
        turn_id: str | None = None,
        call_id: str | None = None,
        args_hash: str | None = None,
    ) -> dict[str, Any]:
        """Resolve a pending approval (`approved_once`, `approved_session`, `denied`)."""
        if decision not in {"approved_once", "approved_session", "denied"}:
            raise ValueError(f"Invalid approval decision: {decision!r}")
        pending = self._pending.get(approval_id)
        if pending is not None:
            _, expected_turn_id, expected_call_id, expected_hash = pending
            if expected_turn_id is not None and turn_id != expected_turn_id:
                raise ValueError("Approval binding mismatch: turn_id does not match.")
            if expected_call_id is not None and call_id != expected_call_id:
                raise ValueError("Approval binding mismatch: call_id does not match.")
            if args_hash != expected_hash:
                raise ValueError("Approval binding mismatch: args_hash does not match.")

        record = self.repos.resolve_approval(
            approval_id, status=decision, decided_by="user", reason=reason
        )
        if record is None:
            raise KeyError(f"Approval not found: {approval_id}")
        if (
            decision == "approved_session"
            and record.risk_level == RiskLevel.MUTATING_WORKSPACE.value
        ):
            self._session_allows.add((record.thread_id, record.tool_name))

        resolved_pending = self._pending.pop(approval_id, None)
        if resolved_pending is not None:
            future = resolved_pending[0]
            if not future.done():
                allowed = decision in {"approved_once", "approved_session"}
                future.set_result((allowed, reason or decision))

        if self.event_bus is not None:
            await self.event_bus.emit(
                "approval.resolved",
                {"approval_id": approval_id, "status": decision, "reason": reason},
                thread_id=record.thread_id,
                turn_id=record.turn_id,
            )
        return record.model_dump()
