"""Canonical SHA-256 bundle trust gate and sandboxed `.agents/hooks.json` runner."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shlex
import subprocess
from pathlib import Path
from typing import Any

from buddhi.storage.repositories import Repositories

MAX_HOOK_TIMEOUT_S = 30.0


def compute_hook_bundle_digest(workspace: Path) -> str | None:
    """Compute SHA-256 over `.agents/hooks.json` and scripts under `.agents/hooks/`."""
    ws = workspace.resolve()
    hooks_json = ws / ".agents" / "hooks.json"
    if not hooks_json.exists():
        return None
    hasher = hashlib.sha256()
    hasher.update(b"hooks.json\x00")
    hasher.update(hooks_json.read_bytes())
    hasher.update(b"\x00")

    hooks_dir = ws / ".agents" / "hooks"
    if hooks_dir.exists():
        for file_path in sorted(p for p in hooks_dir.rglob("*") if p.is_file()):
            rel = file_path.relative_to(ws).as_posix()
            hasher.update(rel.encode("utf-8"))
            hasher.update(b"\x00")
            hasher.update(file_path.read_bytes())
            hasher.update(b"\x00")
    return hasher.hexdigest()


class HookTrustGate:
    """Enforces digest-based trust before executing workspace hook commands."""

    def __init__(self, repos: Repositories) -> None:
        self.repos = repos

    def is_trusted(self, workspace: Path) -> bool:
        current = compute_hook_bundle_digest(workspace)
        if current is None:
            return True
        stored = self.repos.get_hook_trust_digest(str(workspace.resolve()))
        if not stored:
            return False
        return hmac.compare_digest(stored, current)

    def approve(self, workspace: Path) -> str | None:
        digest = compute_hook_bundle_digest(workspace)
        if digest is not None:
            self.repos.set_hook_trust_digest(str(workspace.resolve()), digest)
        return digest

    def run_event(
        self,
        workspace: Path,
        event_name: str,
        payload: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute trusted hooks for an event; fail closed when untrusted."""
        ws = workspace.resolve()
        hooks_json = ws / ".agents" / "hooks.json"
        if not hooks_json.exists():
            return []
        if not self.is_trusted(ws):
            return [
                {
                    "event": event_name,
                    "blocked": True,
                    "reason": "untrusted_hook_bundle",
                    "message": (
                        "Workspace .agents/hooks.json is untrusted. "
                        "Run `buddhi hooks trust` to approve."
                    ),
                }
            ]
        try:
            config = json.loads(hooks_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return [
                {
                    "event": event_name,
                    "blocked": True,
                    "reason": "invalid_json",
                    "message": str(exc),
                }
            ]

        entries = config.get(event_name, [])
        if not isinstance(entries, list):
            return []

        results: list[dict[str, Any]] = []
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if not (k.startswith("BUDDHI_") and "TOKEN" in k.upper())
        }
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("type", "command") != "command":
                continue
            command = entry.get("command")
            if not isinstance(command, str) or not command.strip():
                continue
            timeout = min(float(entry.get("timeout", 10.0)), MAX_HOOK_TIMEOUT_S)
            argv = shlex.split(command, posix=(os.name != "nt"))
            proc = subprocess.run(
                argv,
                cwd=ws,
                env=clean_env,
                input=json.dumps(payload or {}),
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            results.append(
                {
                    "event": event_name,
                    "command": command,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout,
                    "stderr": proc.stderr,
                }
            )
        return results
