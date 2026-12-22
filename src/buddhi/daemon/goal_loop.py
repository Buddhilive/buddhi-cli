"""Autonomous ``/goal`` execution and verification loop with strict path confinement."""

from __future__ import annotations

import asyncio
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from buddhi.core.context_manager import DEFAULT_MAX_TOKEN_BUDGET, ContextManager
from buddhi.daemon.litert_adapter import LiteRTError, ModelAdapter
from buddhi.daemon.protocol import (
    JsonRpcNotification,
    ServerWarningParams,
    TaskPhase,
    TaskStreamParams,
)
from buddhi.memory.security import WINDOWS_RESERVED, redact_secrets
from buddhi.scripts.rtk.runner import run_command_filtered

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase
    from buddhi.core.memory_engine import MemoryEngine
    from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore

MAX_ERROR_SUMMARY_CHARS = 2000
MAX_FULL_REPLACE_LINES = 200
MAX_DIFF_SUMMARY_CHARS = 4000
DEFAULT_VERIFY_TIMEOUT_S = 120.0
_SHELL_CHAIN_TOKENS = frozenset({"&&", "||", ";", "|", ">", "<", ">>", "<<"})
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_SEARCH_BLOCK_RE = re.compile(
    r"<<<FILE:\s*(?P<path>[^>]+?)>>>\s*\n<<<SEARCH>>>\n(?P<search>.*?)\n===\n(?P<replace>.*?)\n<<<END>>>",
    re.DOTALL,
)

GoalEventCallback = Callable[[dict[str, Any]], Awaitable[None] | None]
GoalStatus = Literal["passed", "escalated", "failed", "paused", "cleared"]


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _cap_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    suffix = "...[truncated]"
    return text[: max(0, limit - len(suffix))] + suffix


def _norm_path_key(path: Path) -> str:
    return os.path.normcase(str(path))


def _check_raw_relative_path(raw: str) -> str:
    if "\0" in raw or "\r" in raw or "\n" in raw:
        raise ValueError(f"Invalid control character in path: {raw!r}")
    cleaned = raw.strip().replace("\\", "/")
    if not cleaned:
        raise ValueError("Patch path must not be empty")
    if cleaned.startswith(("//", "/")):
        raise ValueError(f"Absolute or UNC paths are forbidden: {raw!r}")
    if len(cleaned) >= 2 and cleaned[1] == ":":
        raise ValueError(f"Drive-prefixed paths are forbidden: {raw!r}")
    parts = Path(cleaned).parts
    if any(part == ".." for part in parts):
        raise ValueError(f"Path traversal ('..') is forbidden: {raw!r}")
    for part in parts:
        stem = part.split(".", 1)[0].lower()
        if stem in WINDOWS_RESERVED:
            raise ValueError(f"Reserved Windows device name in path: {raw!r}")
    lowered = cleaned.lower()
    if lowered == ".git" or lowered.startswith(".git/"):
        raise ValueError(f"Editing .git internals is forbidden: {raw!r}")
    if lowered.startswith(".buddhi/core.db"):
        raise ValueError(f"Editing .buddhi/core.db directly is forbidden: {raw!r}")
    return cleaned


@dataclass(frozen=True)
class EditPatch:
    """A single validated edit operation targeting one declared file."""

    path: str
    search: str | None = None
    replace: str | None = None
    content: str | None = None


@dataclass(frozen=True)
class GoalResult:
    """Compact outcome envelope returned by ``GoalRunner`` and MCP delegation."""

    task_id: str
    status: GoalStatus
    attempts: int
    diff_summary: str
    verification_output: str
    raw_log_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "task_id": self.task_id,
            "status": self.status,
            "attempts": self.attempts,
            "diff_summary": self.diff_summary,
            "verification_output": self.verification_output,
        }
        if self.raw_log_path is not None:
            payload["raw_log_path"] = self.raw_log_path
        return payload


class PatchValidator:
    """Validates and atomically applies edits strictly inside ``target_files``."""

    def __init__(self, workspace_root: Path, target_files: Sequence[str]) -> None:
        self.workspace_root = workspace_root.resolve(strict=True)
        self._allowed_keys: set[str] = set()
        for raw in target_files:
            resolved = self._resolve_within_workspace(raw)
            self._allowed_keys.add(_norm_path_key(resolved))

    def _resolve_within_workspace(self, raw_path: str) -> Path:
        cleaned = _check_raw_relative_path(raw_path)
        candidate = self.workspace_root / cleaned

        # Reject symlinks anywhere along the path inside the workspace.
        cursor = self.workspace_root
        for part in Path(cleaned).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError(f"Symlink path components are forbidden: {raw_path!r}")

        resolved = candidate.resolve(strict=False)
        ws_norm = _norm_path_key(self.workspace_root)
        res_norm = _norm_path_key(resolved)
        if not (
            res_norm == ws_norm or res_norm.startswith(ws_norm.rstrip(os.sep) + os.sep)
        ):
            raise ValueError(f"Path escapes workspace root: {raw_path!r}")
        if resolved.exists() and not resolved.is_file():
            raise ValueError(f"Target path is not a regular file: {raw_path!r}")
        return resolved

    def validate_path(self, raw_path: str) -> Path:
        """Validate ``raw_path`` is safe and in the declared ``target_files`` allowlist."""
        resolved = self._resolve_within_workspace(raw_path)
        if _norm_path_key(resolved) not in self._allowed_keys:
            raise ValueError(
                f"Edit path {raw_path!r} is not in declared target_files allowlist."
            )
        return resolved

    def apply_patches(self, patches: Sequence[EditPatch]) -> list[Path]:
        """Validate all patches in memory first, then write modified files atomically."""
        if not patches:
            raise ValueError("Model output contained no edit patches.")

        staged: dict[str, tuple[Path, str]] = {}
        for patch in patches:
            target = self.validate_path(patch.path)
            key = _norm_path_key(target)
            if key in staged:
                current = staged[key][1]
            elif target.exists():
                current = target.read_text(encoding="utf-8")
            else:
                current = ""

            if patch.content is not None:
                if (
                    target.exists()
                    and len(current.splitlines()) > MAX_FULL_REPLACE_LINES
                ):
                    raise ValueError(
                        f"Full-file replace rejected for {patch.path!r} "
                        f"(>{MAX_FULL_REPLACE_LINES} lines); use search/replace."
                    )
                staged[key] = (target, patch.content)
            elif patch.search is not None and patch.replace is not None:
                if not target.exists():
                    raise ValueError(
                        f"Cannot apply search/replace to missing file {patch.path!r}"
                    )
                count = current.count(patch.search)
                if count == 0:
                    raise ValueError(f"Search block not found in {patch.path!r}.")
                if count > 1:
                    raise ValueError(
                        f"Search block matched {count} times in {patch.path!r}; must be unique."
                    )
                staged[key] = (target, current.replace(patch.search, patch.replace, 1))
            else:
                raise ValueError(
                    f"Patch for {patch.path!r} must specify either (search, replace) or content."
                )

        written: list[Path] = []
        for target, new_content in staged.values():
            _atomic_write_text(target, new_content)
            written.append(target)
        return written


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    had_original = target.exists()
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".buddhi-tmp-")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        if had_original:
            try:
                shutil.copymode(target, tmp_path)
            except OSError:
                pass
        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def parse_edit_patches(model_output: str) -> list[EditPatch]:
    """Parse structured JSON ``{"patches": [...]}`` or fenced search/replace blocks."""
    raw = model_output.strip()
    if not raw:
        return []

    candidates: list[str] = [raw]
    for match in _FENCED_JSON_RE.finditer(raw):
        candidates.append(match.group(1))

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and isinstance(data.get("patches"), list):
            patches: list[EditPatch] = []
            for item in data["patches"]:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                    raise TypeError(
                        "Each patch entry must be an object with a string 'path'."
                    )
                patches.append(
                    EditPatch(
                        path=item["path"],
                        search=item.get("search"),
                        replace=item.get("replace"),
                        content=item.get("content"),
                    )
                )
            return patches

    block_patches: list[EditPatch] = []
    for match in _SEARCH_BLOCK_RE.finditer(raw):
        block_patches.append(
            EditPatch(
                path=match.group("path").strip(),
                search=match.group("search"),
                replace=match.group("replace"),
            )
        )
    return block_patches


def _parse_verify_cmd(verify_cmd: str) -> list[str]:
    stripped = verify_cmd.strip()
    if not stripped:
        raise ValueError("verify_cmd must not be empty")
    argv = shlex.split(stripped, posix=(os.name != "nt"))
    if os.name == "nt":
        # Strip surrounding double quotes left by posix=False on Windows.
        cleaned_argv: list[str] = []
        for token in argv:
            if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
                cleaned_argv.append(token[1:-1].replace('\\"', '"'))
            else:
                cleaned_argv.append(token)
        argv = cleaned_argv
    for token in argv:
        if token in _SHELL_CHAIN_TOKENS or "`" in token or "$(" in token:
            raise ValueError(f"Shell chaining token forbidden in verify_cmd: {token!r}")
    if not argv:
        raise ValueError("verify_cmd parsed to empty argv")
    return argv


def _capture_git_diff(workspace: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "diff"],
            cwd=str(workspace),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15.0,
            check=False,
        )
        return _cap_text(redact_secrets(proc.stdout or ""), MAX_DIFF_SUMMARY_CHARS)
    except (OSError, subprocess.SubprocessError):
        return ""


async def _emit_event(
    callback: GoalEventCallback | None, method: str, params: dict[str, Any]
) -> None:
    if callback is None:
        return
    envelope = JsonRpcNotification(method=method, params=params).to_dict()
    res = callback(envelope)
    if asyncio.iscoroutine(res):
        await res


class GoalRunner:
    """Executes autonomous ``/goal`` tasks inside the strict 8,000-token context budget."""

    def __init__(
        self,
        db: CoreDatabase,
        workspace: Path,
        adapter: ModelAdapter,
        *,
        memory_engine: MemoryEngine | None = None,
        vector_store: ToolVectorStore | None = None,
        schema_loader: LazySchemaLoader | None = None,
        verify_timeout: float = DEFAULT_VERIFY_TIMEOUT_S,
        max_token_budget: int = DEFAULT_MAX_TOKEN_BUDGET,
    ) -> None:
        self.db = db
        self.workspace = workspace.resolve()
        self.adapter = adapter
        self.memory_engine = memory_engine
        self.vector_store = vector_store
        self.schema_loader = schema_loader
        self.verify_timeout = verify_timeout
        self.max_token_budget = max_token_budget

    def _build_enriched_context(self, goal: str) -> str:
        """Retrieve relevant graph nodes, lazy schemas, and A-MEM notes within budget."""
        from buddhi.core.errors import CoreError

        max_total_chars = max(0, min(2800, self.max_token_budget // 3))
        if max_total_chars == 0:
            return ""

        sections: list[str] = []
        matched_ids: list[str] = []
        with self.db.lock:
            if self.vector_store is not None:
                try:
                    hits = self.vector_store.search(goal, top_k=5)
                except (CoreError, ValueError):
                    hits = []
                if hits:
                    lines = [f"- {h.kind} {h.name}: {h.summary}" for h in hits]
                    sections.append(
                        "Relevant graph/capability nodes:\n"
                        + _cap_text("\n".join(lines), 800)
                    )
                    matched_ids = [
                        h.id for h in hits if h.kind in {"tool", "skill", "code_symbol"}
                    ][:3]

            if self.schema_loader is not None and matched_ids:
                try:
                    schemas = self.schema_loader.load_schemas(matched_ids)
                except (CoreError, ValueError):
                    schemas = {}
                if schemas:
                    schema_text = json.dumps(schemas, ensure_ascii=False)
                    sections.append(
                        "Loaded capability schemas:\n"
                        + _cap_text(redact_secrets(schema_text), 1200)
                    )

            if self.memory_engine is not None:
                try:
                    notes = self.memory_engine.recall(
                        goal, top_k=3, include_archival=False
                    )
                except (CoreError, ValueError):
                    notes = []
                if notes:
                    note_lines = [f"- {redact_secrets(str(n.content))}" for n in notes]
                    sections.append(
                        "Relevant memory notes:\n"
                        + _cap_text("\n".join(note_lines), 800)
                    )

        if not sections:
            return ""
        return _cap_text("\n\n".join(sections), max_total_chars)

    def _insert_task_run(
        self,
        *,
        task_id: str,
        parent_source: str,
        goal: str,
        verify_cmd: str,
        max_attempts: int,
    ) -> None:
        now = _utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO task_runs (
                    id, parent_source, goal, verify_cmd, status,
                    attempts, max_attempts, last_diff, last_error_summary,
                    created_at, completed_at
                )
                VALUES (?, ?, ?, ?, 'pending', 0, ?, NULL, NULL, ?, NULL)
                """,
                (task_id, parent_source, goal, verify_cmd, max_attempts, now),
            )

    def _update_task_run(
        self,
        task_id: str,
        *,
        status: str,
        attempts: int,
        last_diff: str | None = None,
        last_error_summary: str | None = None,
        completed: bool = False,
    ) -> None:
        completed_at = _utc_now_iso() if completed else None
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE task_runs
                SET status = ?,
                    attempts = ?,
                    last_diff = COALESCE(?, last_diff),
                    last_error_summary = COALESCE(?, last_error_summary),
                    completed_at = COALESCE(?, completed_at)
                WHERE id = ?
                """,
                (
                    status,
                    attempts,
                    last_diff,
                    last_error_summary,
                    completed_at,
                    task_id,
                ),
            )

    def _read_target_context(
        self, target_files: Sequence[str], validator: PatchValidator
    ) -> str:
        snippets: list[str] = []
        for raw in target_files:
            try:
                path = validator.validate_path(raw)
            except ValueError:
                continue
            if path.exists() and path.is_file():
                text = _cap_text(
                    path.read_text(encoding="utf-8", errors="replace"), 2000
                )
                snippets.append(f"### {raw}\n{text}")
        return "\n\n".join(snippets)

    async def run(
        self,
        goal: str,
        verify_cmd: str,
        target_files: Sequence[str],
        *,
        parent_source: str = "cli",
        max_attempts: int = 3,
        session_id: str | None = None,
        task_id: str | None = None,
        on_event: GoalEventCallback | None = None,
        resume_event: asyncio.Event | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> GoalResult:
        """Run up to ``max_attempts`` editing and verification cycles."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")

        tid = task_id or f"task:{uuid.uuid4().hex[:12]}"
        sid = session_id or f"sess:{uuid.uuid4().hex[:12]}"
        await asyncio.to_thread(
            self._insert_task_run,
            task_id=tid,
            parent_source=parent_source,
            goal=goal,
            verify_cmd=verify_cmd,
            max_attempts=max_attempts,
        )
        await asyncio.to_thread(
            self._update_task_run, tid, status="running", attempts=0
        )

        validator = PatchValidator(self.workspace, target_files)
        ctx = await asyncio.to_thread(
            ContextManager,
            self.db,
            sid,
            max_token_budget=self.max_token_budget,
            working_context=(
                f"Goal: {goal}\n"
                f"Allowed target_files: {', '.join(target_files)}\n"
                'Respond with JSON: {"patches": [{"path": "...", "search": "...", "replace": "..."}]}'
            ),
        )

        last_error_summary = ""
        last_raw_log: str | None = None
        attempts_used = 0

        async def _emit_phase(
            phase: TaskPhase, token_usage: int, log_line: str
        ) -> None:
            safe_line = redact_secrets(log_line)
            params = TaskStreamParams(
                task_id=tid,
                phase=phase,
                token_usage=token_usage,
                log_line=safe_line,
            ).to_dict()
            await _emit_event(on_event, "task.stream", params)

        async def _append_ctx(role: str, content: str) -> int:
            status = await asyncio.to_thread(ctx.append_message, role, content)
            if status.warning:
                warn = ServerWarningParams(
                    code="CONTEXT_PRESSURE",
                    message=(
                        f"Context utilization at {status.utilization * 100:.1f}% "
                        f"({status.active_tokens}/{status.max_token_budget} tokens)."
                    ),
                    task_id=tid,
                    session_id=sid,
                    active_tokens=status.active_tokens,
                    max_token_budget=status.max_token_budget,
                ).to_dict()
                await _emit_event(on_event, "server.warning", warn)
            return status.active_tokens

        last_tokens = 0
        for attempt in range(1, max_attempts + 1):
            if cancel_event is not None and cancel_event.is_set():
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="cleared",
                    attempts=attempts_used,
                    completed=True,
                )
                return GoalResult(
                    task_id=tid,
                    status="cleared",
                    attempts=attempts_used,
                    diff_summary=await asyncio.to_thread(
                        _capture_git_diff, self.workspace
                    ),
                    verification_output="Goal cleared by user.",
                )
            if resume_event is not None and not resume_event.is_set():
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="paused",
                    attempts=attempts_used,
                )
                await _emit_phase(
                    "context", last_tokens, "Goal paused; awaiting resume."
                )
                await resume_event.wait()
                if cancel_event is not None and cancel_event.is_set():
                    continue
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="running",
                    attempts=attempts_used,
                )
            attempts_used = attempt

            # 1. Context phase
            if attempt == 1:
                file_ctx = await asyncio.to_thread(
                    self._read_target_context, target_files, validator
                )
                enriched_ctx = await asyncio.to_thread(
                    self._build_enriched_context, goal
                )
                combined_ctx = f"Target context:\n{file_ctx}"
                if enriched_ctx:
                    combined_ctx = f"{combined_ctx}\n\n{enriched_ctx}"
                active_tokens = await _append_ctx("user", combined_ctx)
            else:
                active_tokens = await _append_ctx(
                    "user",
                    f"Attempt {attempt - 1} failed. Error summary:\n{last_error_summary}",
                )
            window = await asyncio.to_thread(ctx.build_prompt_window)
            await _emit_phase(
                "context",
                max(active_tokens, window.total_tokens),
                f"Attempt {attempt}/{max_attempts}: context prepared ({window.total_tokens} tokens).",
            )

            # 2. Reason phase
            await _emit_phase(
                "reason",
                window.total_tokens,
                f"Attempt {attempt}: invoking {self.adapter.model_name}.",
            )

            token_usage = window.total_tokens

            async def _on_chunk(chunk: str, usage: int = token_usage) -> None:
                await _emit_phase("reason", usage, chunk)

            try:
                model_output = await self.adapter.generate(window, on_token=_on_chunk)
            except LiteRTError as exc:
                last_error_summary = _cap_text(
                    redact_secrets(str(exc)), MAX_ERROR_SUMMARY_CHARS
                )
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="running",
                    attempts=attempt,
                    last_error_summary=last_error_summary,
                )
                await _emit_phase(
                    "reason",
                    window.total_tokens,
                    f"Adapter error: {last_error_summary}",
                )
                continue

            await _append_ctx("assistant", model_output)

            # 3. Tool phase (validate & apply patches atomically)
            try:
                patches = parse_edit_patches(model_output)
                written = await asyncio.to_thread(validator.apply_patches, patches)
                rel_written = [str(p.relative_to(self.workspace)) for p in written]
                await _emit_phase(
                    "tool",
                    window.total_tokens,
                    f"Applied patches to: {', '.join(rel_written)}",
                )
            except (ValueError, OSError) as exc:
                last_error_summary = _cap_text(
                    redact_secrets(f"Patch validation failed: {exc}"),
                    MAX_ERROR_SUMMARY_CHARS,
                )
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="running",
                    attempts=attempt,
                    last_error_summary=last_error_summary,
                )
                await _emit_phase("tool", window.total_tokens, last_error_summary)
                continue

            # 4. Verify phase (RTK-compressed, shell=False, timeout-protected)
            last_tokens = window.total_tokens
            await _emit_phase(
                "verify",
                window.total_tokens,
                f"Running verification: {redact_secrets(verify_cmd)}",
            )
            try:
                argv = _parse_verify_cmd(verify_cmd)
                verify_result = await asyncio.to_thread(
                    run_command_filtered,
                    argv,
                    cwd=self.workspace,
                    raw_dir=self.workspace / ".buddhi" / "rtk" / "raw",
                    record_savings=False,
                    timeout=self.verify_timeout,
                    allow_shell_fallback=False,
                )
            except ValueError as exc:
                last_error_summary = _cap_text(
                    redact_secrets(str(exc)), MAX_ERROR_SUMMARY_CHARS
                )
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="running",
                    attempts=attempt,
                    last_error_summary=last_error_summary,
                )
                await _emit_phase("verify", window.total_tokens, last_error_summary)
                continue

            safe_output = _cap_text(
                redact_secrets(
                    verify_result.filtered_output or verify_result.raw_output
                ),
                MAX_ERROR_SUMMARY_CHARS,
            )
            last_raw_log = verify_result.raw_log_path

            if verify_result.exit_code == 0:
                diff_summary = await asyncio.to_thread(
                    _capture_git_diff, self.workspace
                )
                await asyncio.to_thread(
                    self._update_task_run,
                    tid,
                    status="passed",
                    attempts=attempt,
                    last_diff=diff_summary,
                    last_error_summary="",
                    completed=True,
                )
                if self.memory_engine is not None:
                    await asyncio.to_thread(
                        self.memory_engine.create_note,
                        content=redact_secrets(
                            f"Verified goal '{goal}' in {attempt} attempt(s).\n\n{diff_summary}"
                        ),
                        source_type="verification",
                        context_description=f"Goal passed: {goal[:120]}",
                        keywords=["goal", "verification", "passed"],
                        tags=["verification"],
                    )
                await _emit_phase(
                    "verify", window.total_tokens, "Verification PASSED (exit code 0)."
                )
                return GoalResult(
                    task_id=tid,
                    status="passed",
                    attempts=attempt,
                    diff_summary=diff_summary,
                    verification_output=safe_output,
                    raw_log_path=last_raw_log,
                )

            last_error_summary = (
                safe_output
                or f"Verification failed with exit code {verify_result.exit_code}."
            )
            await asyncio.to_thread(
                self._update_task_run,
                tid,
                status="running",
                attempts=attempt,
                last_error_summary=last_error_summary,
            )
            await _emit_phase(
                "verify",
                window.total_tokens,
                f"Verification FAILED (exit {verify_result.exit_code}).",
            )

        # Exhausted max_attempts: escalate, leave working-tree edits intact
        diff_summary = await asyncio.to_thread(_capture_git_diff, self.workspace)
        capped_error = _cap_text(
            redact_secrets(last_error_summary), MAX_ERROR_SUMMARY_CHARS
        )
        await asyncio.to_thread(
            self._update_task_run,
            tid,
            status="escalated",
            attempts=attempts_used,
            last_diff=diff_summary,
            last_error_summary=capped_error,
            completed=True,
        )
        await _emit_phase(
            "verify",
            last_tokens,
            f"Verification ESCALATED after {attempts_used} attempt(s).",
        )
        return GoalResult(
            task_id=tid,
            status="escalated",
            attempts=attempts_used,
            diff_summary=diff_summary,
            verification_output=capped_error,
            raw_log_path=last_raw_log,
        )
