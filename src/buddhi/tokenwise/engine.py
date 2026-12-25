"""Core PostToolUse and Stop hook execution engine for TokenWise."""

from __future__ import annotations

import json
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


def handle_post_tool_use(
    payload: dict[str, Any],
    *,
    repo_root: Path | None = None,
    store: TokenWiseStore | None = None,
) -> dict[str, Any]:
    """Process an Antigravity PostToolUse hook payload. Fail-open: returns {} on skip/error."""
    t0 = time.perf_counter_ns()
    try:
        if payload.get("error"):
            return {}
        tool_call = payload.get("toolCall") or {}
        if not isinstance(tool_call, dict):
            return {}
        tool_name = str(tool_call.get("name") or "")
        args = tool_call.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        result_text = payload.get("result")
        if not isinstance(result_text, str) or not result_text:
            return {}

        lower_name = tool_name.lower()
        root = repo_root or resolve_repo_root(str(payload.get("cwd") or Path.cwd()))
        tw_store = store or TokenWiseStore(tokenwise_db_path(root))
        session_id = _extract_session_id(payload)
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
