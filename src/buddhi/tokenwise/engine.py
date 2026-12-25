"""Core PostToolUse and Stop hook execution engine for TokenWise."""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path
from typing import Any

from buddhi.core.paths import compute_repo_id, resolve_repo_root
from buddhi.tokenwise.evolve import evolve_rules
from buddhi.tokenwise.filters import (
    apply_deterministic_filter,
    apply_learned_rule,
    extract_command_sig,
)
from buddhi.tokenwise.gemma import load_gemma_config, summarize_with_gemma
from buddhi.tokenwise.report import format_savings_card
from buddhi.tokenwise.store import (
    TokenWiseStore,
    mirror_subagent_to_duckdb,
    mirror_to_duckdb,
    sha256_text,
    tokenwise_db_path,
)
from buddhi.tokenwise.tokens import count_tokens

_MIN_RAW_TOKENS = 200
_MIN_SAVED_TOKENS = 30
_MIN_SAVED_RATIO = 0.15

_READ_TOOLS: frozenset[str] = frozenset({"read_file", "view_file", "read", "buddhi_read"})
_CMD_TOOLS: frozenset[str] = frozenset(
    {"run_command", "bash", "shell", "execute_command", "powershell", "pwsh"}
)
_SUBAGENT_TOOL = "invoke_subagent"
_SKIP_WRAP_SUBSTRINGS: tuple[str, ...] = (
    "buddhi.tokenwise.wrap",
    "buddhi tokenwise",
    "litert-lm",
)


def _extract_session_id(payload: dict[str, Any]) -> str:
    for key in ("conversationId", "sessionId", "session_id", "conversation_id"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()[:64]
    return "default"


def _extract_read_key(tool_name: str, args: dict[str, Any]) -> tuple[str, str]:
    path = str(args.get("Path") or args.get("path") or args.get("file_path") or "")
    start = args.get("StartLine") or args.get("start_line") or args.get("offset") or 1
    end = args.get("EndLine") or args.get("end_line") or args.get("limit") or ""
    symbol = args.get("symbol") or ""
    key = json.dumps([tool_name.lower(), path, start, end, symbol], separators=(",", ":"))
    return key, path or tool_name


def _handle_repeat_read(
    *,
    store: TokenWiseStore,
    repo_root: Path,
    session_id: str,
    tool_name: str,
    args: dict[str, Any],
    result_text: str,
    step_idx: int,
    t0: int,
) -> dict[str, Any]:
    read_key, label = _extract_read_key(tool_name, args)
    digest = sha256_text(result_text)
    raw_tokens = count_tokens(result_text)
    seen = store.get_seen_read(session_id, read_key)

    if (
        seen is not None
        and seen.sha256 == digest
        and not seen.noted
        and raw_tokens >= _MIN_RAW_TOKENS
    ):
        note = (
            f"[tokenwise: `{label}` is unchanged since step {seen.step_idx} in this conversation "
            "(same range, same content). Read again if you need the full text repeated.]"
        )
        out_tokens = count_tokens(note)
        saved = max(0, raw_tokens - out_tokens)
        if saved >= _MIN_SAVED_TOKENS:
            blob_id = store.save_blob(
                raw_text=result_text,
                raw_tokens=raw_tokens,
                command_sig="repeat-read",
                tool_name=tool_name,
            )
            card = format_savings_card(raw_tokens, out_tokens, blob_id)
            final_text = f"{note}\n{card}"
            store.put_seen_read(session_id, read_key, sha256=digest, step_idx=step_idx, noted=True)
            dur_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            store.record_event(
                session_id=session_id,
                repo_id=compute_repo_id(repo_root),
                tool_name=tool_name,
                command_sig="repeat-read",
                raw_command=label,
                filter_name="repeat-read",
                engine="repeat-read",
                raw_tokens=raw_tokens,
                out_tokens=count_tokens(final_text),
                duration_ms=dur_ms,
                blob_id=blob_id,
            )
            mirror_to_duckdb(
                repo_root=repo_root,
                tool_name=tool_name,
                command_sig="repeat-read",
                engine="repeat-read",
                filter_name="repeat-read",
                raw_tokens=raw_tokens,
                out_tokens=count_tokens(final_text),
                saved_tokens=max(0, raw_tokens - count_tokens(final_text)),
                duration_ms=dur_ms,
            )
            return {"overwriteResult": final_text}

    store.put_seen_read(session_id, read_key, sha256=digest, step_idx=step_idx, noted=False)
    return {}


def _quote_shell_arg(value: str) -> str:
    if sys.platform == "win32":
        return "'" + value.replace("'", "''") + "'"
    return "'" + value.replace("'", "'\\''") + "'"


def _build_wrapped_command(
    *,
    raw_command: str,
    tool_call_id: str,
    session_id: str,
    repo_root: Path,
    tool_name: str,
    python_exe: str | None = None,
) -> str:
    py = python_exe or sys.executable
    b64 = base64.b64encode(raw_command.encode("utf-8")).decode("ascii")
    args = [
        "-m",
        "buddhi.tokenwise.wrap",
        "--tool-call-id",
        _quote_shell_arg(tool_call_id),
        "--session-id",
        _quote_shell_arg(session_id),
        "--repo-root",
        _quote_shell_arg(str(repo_root)),
        "--tool-name",
        _quote_shell_arg(tool_name),
        "--cmd-b64",
        b64,
    ]
    if sys.platform == "win32":
        py_part = f"& {_quote_shell_arg(py)}" if any(ch.isspace() for ch in py) else py
        return " ".join([py_part, *args])
    py_part = _quote_shell_arg(py) if any(ch.isspace() for ch in py) else py
    return " ".join([py_part, *args])


def handle_pre_tool_use(
    payload: dict[str, Any],
    *,
    repo_root: Path | None = None,
    store: TokenWiseStore | None = None,
) -> dict[str, Any]:
    """Handle Antigravity PreToolUse hook: wrap `run_command` and record subagent starts."""
    try:
        tool_call = payload.get("toolCall") or {}
        if not isinstance(tool_call, dict):
            return {}
        tool_name = str(tool_call.get("name") or "")
        tool_call_id = str(tool_call.get("id") or "")
        args = tool_call.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        lower_name = tool_name.lower()
        root = repo_root or resolve_repo_root(str(payload.get("cwd") or Path.cwd()))
        session_id = _extract_session_id(payload)

        if lower_name == _SUBAGENT_TOOL:
            type_name = str(args.get("TypeName") or args.get("type_name") or "").strip()
            if type_name == "terminal-runner":
                tw_store = store or TokenWiseStore(tokenwise_db_path(root))
                tw_store.save_subagent_start(
                    tool_call_id=tool_call_id,
                    session_id=session_id,
                    type_name=type_name,
                    role=str(args.get("Role") or args.get("role") or ""),
                    model=str(args.get("Model") or args.get("model") or "inherit"),
                    started_at_ms=time.time() * 1000.0,
                )
            return {}

        if lower_name not in _CMD_TOOLS:
            return {}
        if bool(args.get("IsDaemon")):
            return {}
        raw_command = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
        if not raw_command.strip():
            return {}
        lower_cmd = raw_command.lower()
        if any(marker in lower_cmd for marker in _SKIP_WRAP_SUBSTRINGS):
            return {}

        wrapped = _build_wrapped_command(
            raw_command=raw_command,
            tool_call_id=tool_call_id,
            session_id=session_id,
            repo_root=root,
            tool_name=tool_name,
        )
        return {"decision": "allow", "overwrite": {"CommandLine": wrapped}}
    except Exception:  # noqa: BLE001 - strict fail-open
        return {}


def _handle_post_wrapped_run(
    *,
    store: TokenWiseStore,
    repo_root: Path,
    tool_call_id: str,
    session_id: str,
) -> dict[str, Any]:
    """Host-side Stage 2: mirror wrapped run to DuckDB and optionally upgrade with Gemma."""
    run = store.get_run(tool_call_id)
    if run is None or int(run.get("mirrored") or 0):
        return {}

    raw_tokens = int(run.get("raw_tokens") or 0)
    det_tokens = int(run.get("det_tokens") or raw_tokens)
    out_tokens = int(run.get("out_tokens") or raw_tokens)
    engine = str(run.get("engine") or "passthrough")
    filter_name = str(run.get("filter_name") or "none")
    command_sig = str(run.get("command_sig") or "")
    raw_command = str(run.get("raw_command") or "")
    tool_name = str(run.get("tool_name") or "run_command")
    duration_ms = float(run.get("duration_ms") or 0.0)
    exit_code = int(run.get("exit_code") or 0)
    blob_id = run.get("blob_id")
    det_text = str(run.get("det_text") or "")

    fallback_reason: str | None = None
    gemma_cfg = load_gemma_config()
    if (
        det_text
        and raw_tokens >= gemma_cfg.min_raw_tokens
        and det_tokens >= gemma_cfg.min_det_tokens
    ):
        summary, err = summarize_with_gemma(
            det_text,
            command=raw_command,
            det_tokens=det_tokens,
            cfg=gemma_cfg,
        )
        if summary is not None and blob_id:
            card = format_savings_card(raw_tokens, count_tokens(summary), str(blob_id))
            final_text = f"{summary}\n{card}"
            final_tokens = count_tokens(final_text)
            if final_tokens < out_tokens:
                saved = max(0, raw_tokens - final_tokens)
                gemma_filter = f"{filter_name}+gemma"
                store.mark_run_mirrored(
                    tool_call_id,
                    engine="gemma",
                    filter_name=gemma_filter,
                    out_tokens=final_tokens,
                    saved_tokens=saved,
                )
                store.record_event(
                    session_id=session_id,
                    repo_id=compute_repo_id(repo_root),
                    tool_name=tool_name,
                    command_sig=command_sig,
                    raw_command=raw_command,
                    filter_name=gemma_filter,
                    engine="gemma",
                    raw_tokens=raw_tokens,
                    out_tokens=final_tokens,
                    duration_ms=duration_ms,
                    blob_id=str(blob_id),
                    rule_id=run.get("rule_id"),
                )
                mirror_to_duckdb(
                    repo_root=repo_root,
                    tool_name=tool_name,
                    command_sig=command_sig,
                    engine="gemma",
                    filter_name=gemma_filter,
                    raw_tokens=raw_tokens,
                    out_tokens=final_tokens,
                    saved_tokens=saved,
                    duration_ms=duration_ms,
                    exit_code=exit_code,
                )
                return {"overwriteResult": final_text}
        else:
            fallback_reason = err

    saved_tokens = max(0, raw_tokens - out_tokens)
    store.mark_run_mirrored(tool_call_id)
    mirror_to_duckdb(
        repo_root=repo_root,
        tool_name=tool_name,
        command_sig=command_sig,
        engine=engine,
        filter_name=filter_name,
        raw_tokens=raw_tokens,
        out_tokens=out_tokens,
        saved_tokens=saved_tokens,
        duration_ms=duration_ms,
        fallback_reason=fallback_reason,
        exit_code=exit_code,
    )
    return {}


def handle_post_tool_use(
    payload: dict[str, Any],
    *,
    repo_root: Path | None = None,
    store: TokenWiseStore | None = None,
) -> dict[str, Any]:
    """Process an Antigravity PostToolUse hook payload. Fail-open: returns {} on skip/error."""
    t0 = time.perf_counter_ns()
    try:
        tool_call = payload.get("toolCall") or {}
        if not isinstance(tool_call, dict):
            return {}
        tool_name = str(tool_call.get("name") or "")
        tool_call_id = str(tool_call.get("id") or "")
        args = tool_call.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        lower_name = tool_name.lower()
        root = repo_root or resolve_repo_root(str(payload.get("cwd") or Path.cwd()))
        session_id = _extract_session_id(payload)

        if lower_name == _SUBAGENT_TOOL:
            tw_store = store or TokenWiseStore(tokenwise_db_path(root))
            start = tw_store.pop_subagent_start(tool_call_id)
            type_name = str(
                (start or {}).get("type_name")
                or args.get("TypeName")
                or args.get("type_name")
                or ""
            ).strip()
            if type_name == "terminal-runner":
                started_ms = float((start or {}).get("started_at_ms") or 0.0)
                dur_ms = max(0.0, (time.time() * 1000.0) - started_ms) if started_ms else 0.0
                status = "error" if payload.get("error") else "ok"
                mirror_subagent_to_duckdb(
                    repo_root=root,
                    type_name=type_name,
                    role=str((start or {}).get("role") or args.get("Role") or ""),
                    model=str((start or {}).get("model") or args.get("Model") or "inherit"),
                    duration_ms=dur_ms,
                    status=status,
                )
            return {}

        result_text = payload.get("result")
        if not isinstance(result_text, str) or not result_text:
            # Antigravity PostToolUse omits `result`: hand off Stage 2 from wrapper run.
            if lower_name in _CMD_TOOLS and tool_call_id:
                tw_store = store or TokenWiseStore(tokenwise_db_path(root))
                return _handle_post_wrapped_run(
                    store=tw_store,
                    repo_root=root,
                    tool_call_id=tool_call_id,
                    session_id=session_id,
                )
            return {}

        if payload.get("error"):
            return {}

        tw_store = store or TokenWiseStore(tokenwise_db_path(root))
        step_idx = int(payload.get("stepIdx") or 0)

        if lower_name in _READ_TOOLS:
            return _handle_repeat_read(
                store=tw_store,
                repo_root=root,
                session_id=session_id,
                tool_name=tool_name,
                args=args,
                result_text=result_text,
                step_idx=step_idx,
                t0=t0,
            )

        if lower_name not in _CMD_TOOLS:
            return {}

        raw_command = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
        raw_tokens = count_tokens(result_text)
        if raw_tokens < _MIN_RAW_TOKENS:
            return {}

        command_sig = extract_command_sig(raw_command)
        det = apply_deterministic_filter(result_text, raw_command)
        best_text = det.text
        best_tokens = count_tokens(best_text)
        best_filter = det.filter_name
        engine = "deterministic"
        rule_id: str | None = None

        active_rule = tw_store.get_active_rule(command_sig) if command_sig else None
        if active_rule is not None and raw_tokens >= active_rule.min_raw_tokens:
            learned_text = apply_learned_rule(result_text, active_rule)
            learned_tokens = count_tokens(learned_text)
            if learned_tokens < best_tokens:
                best_text = learned_text
                best_tokens = learned_tokens
                best_filter = f"learned:{command_sig}"
                engine = "learned"
                rule_id = active_rule.rule_id

        fallback_reason: str | None = None
        gemma_cfg = load_gemma_config()
        if raw_tokens >= gemma_cfg.min_raw_tokens and best_tokens >= gemma_cfg.min_det_tokens:
            summary, err = summarize_with_gemma(
                best_text,
                command=raw_command,
                det_tokens=best_tokens,
                cfg=gemma_cfg,
            )
            if summary is not None:
                best_text = summary
                best_tokens = count_tokens(summary)
                best_filter = f"{best_filter}+gemma"
                engine = "gemma"
            else:
                fallback_reason = err

        saved_tokens = max(0, raw_tokens - best_tokens)
        saved_ratio = saved_tokens / raw_tokens if raw_tokens > 0 else 0.0
        dur_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        repo_id = compute_repo_id(root)

        if saved_tokens < _MIN_SAVED_TOKENS or saved_ratio < _MIN_SAVED_RATIO:
            # Store large poorly-reduced samples so self-evolution can learn from them
            blob_id = None
            if raw_tokens >= 300:
                blob_id = tw_store.save_blob(
                    raw_text=result_text,
                    raw_tokens=raw_tokens,
                    command_sig=command_sig,
                    tool_name=tool_name,
                )
            tw_store.record_event(
                session_id=session_id,
                repo_id=repo_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name=best_filter,
                engine="passthrough",
                fallback_reason=fallback_reason,
                raw_tokens=raw_tokens,
                out_tokens=raw_tokens,
                duration_ms=dur_ms,
                blob_id=blob_id,
                rule_id=rule_id,
            )
            return {}

        blob_id = tw_store.save_blob(
            raw_text=result_text,
            raw_tokens=raw_tokens,
            command_sig=command_sig,
            tool_name=tool_name,
        )
        card = format_savings_card(raw_tokens, best_tokens, blob_id)
        final_text = f"{best_text}\n{card}"
        final_tokens = count_tokens(final_text)
        if final_tokens >= raw_tokens:
            return {}

        tw_store.record_event(
            session_id=session_id,
            repo_id=repo_id,
            tool_name=tool_name,
            command_sig=command_sig,
            raw_command=raw_command,
            filter_name=best_filter,
            engine=engine,
            fallback_reason=fallback_reason,
            raw_tokens=raw_tokens,
            out_tokens=final_tokens,
            duration_ms=dur_ms,
            blob_id=blob_id,
            rule_id=rule_id,
        )
        mirror_to_duckdb(
            repo_root=root,
            tool_name=tool_name,
            command_sig=command_sig,
            engine=engine,
            filter_name=best_filter,
            raw_tokens=raw_tokens,
            out_tokens=final_tokens,
            saved_tokens=max(0, raw_tokens - final_tokens),
            duration_ms=dur_ms,
            fallback_reason=fallback_reason,
        )
        return {"overwriteResult": final_text}
    except Exception:
        return {}


def handle_stop_hook(
    payload: dict[str, Any],
    *,
    repo_root: Path | None = None,
    store: TokenWiseStore | None = None,
) -> dict[str, Any]:
    """Run lightweight self-evolution on Stop hook. Fail-open."""
    try:
        root = repo_root or resolve_repo_root(str(payload.get("cwd") or Path.cwd()))
        db_file = tokenwise_db_path(root)
        if store is None and not db_file.is_file():
            return {}
        tw_store = store or TokenWiseStore(db_file)
        evolve_rules(tw_store, min_samples=3, use_gemma=True)
        return {}
    except Exception:
        return {}
