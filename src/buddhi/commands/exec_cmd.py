"""Headless ``buddhi exec`` command for scriptable ``/goal`` delegation."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import typer

from buddhi.daemon.litert_adapter import DEFAULT_MODEL_NAME
from buddhi.memory.security import redact_secrets


def _emit_ndjson(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, ensure_ascii=False), err=False)


def _build_terminal_result(
    *,
    status: str,
    stop_reason: str,
    final_text: str,
    session_id: str,
    turn_id: str,
    model: str,
    workspace: Path,
    exit_code: int,
    error: str | None = None,
) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "type": "result",
        "status": status,
        "stopReason": stop_reason,
        "finalText": redact_secrets(final_text),
        "sessionId": session_id,
        "turnId": turn_id,
        "model": model,
        "effort": "default",
        "workspace": str(workspace),
        "exitCode": exit_code,
    }
    if error is not None:
        obj["error"] = redact_secrets(error)
    return obj


def _resolve_adapter() -> Any:
    """Adapter factory seam (monkeypatchable in CLI tests)."""
    from buddhi.daemon.litert_adapter import LiteRTLMAdapter

    return LiteRTLMAdapter()


_DEFAULT_WORKSPACE_OPT = typer.Option(
    Path("."), "--workspace", help="Workspace root directory."
)


def exec_cmd(
    goal: str = typer.Option(..., "--goal", help="Goal objective to execute."),
    verify: str = typer.Option(
        ..., "--verify", help="Verification command (exit 0 = passed)."
    ),
    files: str = typer.Option(
        "",
        "--files",
        help="Comma-separated list of target file paths allowed for editing.",
    ),
    max_attempts: int = typer.Option(
        3, "--max-attempts", help="Maximum retry attempts."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit NDJSON events to stdout."),
    json_result: bool = typer.Option(
        False, "--json-result", help="Emit final JSON result object to stdout."
    ),
    detach: bool = typer.Option(
        False,
        "--detach",
        help="Start the task asynchronously and exit 0 with detached metadata.",
    ),
    transcript: str = typer.Option(
        "normal",
        "--transcript",
        help="Human transcript verbosity: summary, normal, or verbose.",
    ),
    workspace: Path = _DEFAULT_WORKSPACE_OPT,
) -> None:
    """Execute a headless ``/goal`` task with machine-readable output and exit codes."""
    ws_root = workspace.resolve()
    norm_transcript = transcript.strip().lower()
    if norm_transcript not in ("summary", "normal", "verbose"):
        typer.echo(
            f"Error: Invalid --transcript value {transcript!r}; expected summary, normal, or verbose.",
            err=True,
        )
        raise typer.Exit(code=1)
    target_files = [f.strip() for f in files.split(",") if f.strip()]
    session_id = f"sess:{uuid.uuid4().hex[:12]}"
    turn_id = f"turn:{uuid.uuid4().hex[:12]}"

    if detach:
        cmd = [
            sys.executable,
            "-m",
            "buddhi",
            "exec",
            "--goal",
            goal,
            "--verify",
            verify,
            "--files",
            files,
            "--max-attempts",
            str(max_attempts),
            "--workspace",
            str(ws_root),
            "--json-result",
        ]
        spawn_kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
        }
        if os.name == "nt":
            spawn_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            spawn_kwargs["start_new_session"] = True
        subprocess.Popen(cmd, **spawn_kwargs)
        _emit_ndjson(
            {
                "threadId": session_id,
                "turnId": turn_id,
                "status": "running",
                "detached": True,
            }
        )
        raise typer.Exit(code=0)

    adapter = _resolve_adapter()
    model_name = getattr(adapter, "model_name", DEFAULT_MODEL_NAME)

    try:
        from buddhi.core.db import CoreDatabase
        from buddhi.core.embeddings import create_embedding_provider
        from buddhi.core.memory_engine import MemoryEngine
        from buddhi.daemon.goal_loop import GoalRunner
    except ImportError as exc:
        msg = f'Missing optional core dependencies: {exc}. Install with: uv pip install "buddhi-ai[core]"'
        typer.echo(msg, err=True)
        if json_result:
            _emit_ndjson(
                _build_terminal_result(
                    status="error",
                    stop_reason="missing_dependency",
                    final_text="",
                    session_id=session_id,
                    turn_id=turn_id,
                    model=model_name,
                    workspace=ws_root,
                    exit_code=1,
                    error=msg,
                )
            )
        raise typer.Exit(code=1) from exc

    async def _on_event(envelope: dict[str, Any]) -> None:
        if as_json:
            _emit_ndjson(envelope)
        elif norm_transcript != "summary":
            params = envelope.get("params", {})
            line = params.get("log_line") or params.get("message") or ""
            if line:
                phase = params.get("phase")
                prefix = f"[{phase}] " if norm_transcript == "verbose" and phase else ""
                typer.echo(f"{prefix}{redact_secrets(str(line))}", err=True)

    try:
        with CoreDatabase(ws_root, embedding_dim=768) as db:
            from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore

            provider = create_embedding_provider(dimension=768)
            mem = MemoryEngine(db, provider)
            vector_store = ToolVectorStore(db, provider)
            schema_loader = LazySchemaLoader(db)
            runner = GoalRunner(
                db=db,
                workspace=ws_root,
                adapter=adapter,
                memory_engine=mem,
                vector_store=vector_store,
                schema_loader=schema_loader,
            )
            result = asyncio.run(
                runner.run(
                    goal=goal,
                    verify_cmd=verify,
                    target_files=target_files,
                    parent_source="cli_exec",
                    max_attempts=max_attempts,
                    session_id=session_id,
                    on_event=_on_event,
                )
            )
    except KeyboardInterrupt:
        if json_result:
            _emit_ndjson(
                _build_terminal_result(
                    status="interrupted",
                    stop_reason="interrupted",
                    final_text="Interrupted by user.",
                    session_id=session_id,
                    turn_id=turn_id,
                    model=model_name,
                    workspace=ws_root,
                    exit_code=130,
                    error="KeyboardInterrupt",
                )
            )
        typer.echo("Interrupted.", err=True)
        raise typer.Exit(code=130) from None
    except Exception as exc:
        err_text = redact_secrets(str(exc))
        typer.echo(f"Error: {err_text}", err=True)
        if json_result:
            _emit_ndjson(
                _build_terminal_result(
                    status="error",
                    stop_reason="error",
                    final_text="",
                    session_id=session_id,
                    turn_id=turn_id,
                    model=model_name,
                    workspace=ws_root,
                    exit_code=1,
                    error=err_text,
                )
            )
        raise typer.Exit(code=1) from exc

    exit_code = 0 if result.status == "passed" else 1
    if json_result:
        _emit_ndjson(
            _build_terminal_result(
                status=result.status,
                stop_reason="verified" if result.status == "passed" else result.status,
                final_text=result.verification_output or f"Task {result.status}.",
                session_id=session_id,
                turn_id=turn_id,
                model=model_name,
                workspace=ws_root,
                exit_code=exit_code,
                error=None if result.status == "passed" else result.verification_output,
            )
        )
    elif not as_json:
        typer.echo(
            f"status={result.status} attempts={result.attempts} task_id={result.task_id}"
        )
    raise typer.Exit(code=exit_code)
