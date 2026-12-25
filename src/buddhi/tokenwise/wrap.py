"""Sandbox-safe command wrapper invoked by TokenWise `PreToolUse` overwrite.

Executes the base64-encoded original shell command, preserves its exact exit
code, saves raw output blobs and deterministic/learned filter results into the
workspace-local `.buddhi/tokenwise.db`, and prints compressed output with a
recall card when savings meet the threshold.
"""

from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
import sys
import time
from pathlib import Path

from buddhi.core.paths import compute_repo_id, resolve_repo_root
from buddhi.tokenwise.filters import (
    apply_deterministic_filter,
    apply_learned_rule,
    extract_command_sig,
)
from buddhi.tokenwise.report import format_savings_card
from buddhi.tokenwise.store import TokenWiseStore, tokenwise_db_path
from buddhi.tokenwise.tokens import count_tokens

_MIN_RAW_TOKENS = 200
_MIN_SAVED_TOKENS = 30
_MIN_SAVED_RATIO = 0.15


def _shell_argv(raw_command: str) -> list[str]:
    if sys.platform == "win32":
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell:
            # Preserve exact native exit code; pwsh -Command collapses non-zero codes to 1.
            script = (
                f"{raw_command}\n"
                "if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) { exit $LASTEXITCODE } "
                "elseif (-not $?) { exit 1 }"
            )
            return [shell, "-NoProfile", "-Command", script]
        return ["cmd.exe", "/c", raw_command]
    return ["/bin/sh", "-c", raw_command]


def run_wrapped(
    *,
    raw_command: str,
    tool_call_id: str,
    session_id: str,
    repo_root: Path,
    tool_name: str = "run_command",
) -> int:
    t0 = time.perf_counter_ns()
    proc = subprocess.run(
        _shell_argv(raw_command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = proc.stdout or ""
    exit_code = int(proc.returncode)
    dur_ms = (time.perf_counter_ns() - t0) / 1_000_000.0

    try:
        store = TokenWiseStore(tokenwise_db_path(repo_root))
        repo_id = compute_repo_id(repo_root)
        raw_tokens = count_tokens(output)
        command_sig = extract_command_sig(raw_command)

        if raw_tokens < _MIN_RAW_TOKENS:
            store.record_event(
                session_id=session_id,
                repo_id=repo_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name="none",
                engine="passthrough",
                raw_tokens=raw_tokens,
                out_tokens=raw_tokens,
                duration_ms=dur_ms,
            )
            store.save_run(
                tool_call_id=tool_call_id,
                session_id=session_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name="none",
                engine="passthrough",
                raw_tokens=raw_tokens,
                det_tokens=raw_tokens,
                out_tokens=raw_tokens,
                exit_code=exit_code,
                duration_ms=dur_ms,
            )
            sys.stdout.write(output)
            sys.stdout.flush()
            return exit_code

        det = apply_deterministic_filter(output, raw_command)
        best_text = det.text
        best_tokens = count_tokens(best_text)
        best_filter = det.filter_name
        engine = "deterministic"
        rule_id: str | None = None

        active_rule = store.get_active_rule(command_sig) if command_sig else None
        if active_rule is not None and raw_tokens >= active_rule.min_raw_tokens:
            learned_text = apply_learned_rule(output, active_rule)
            learned_tokens = count_tokens(learned_text)
            if learned_tokens < best_tokens:
                best_text = learned_text
                best_tokens = learned_tokens
                best_filter = f"learned:{command_sig}"
                engine = "learned"
                rule_id = active_rule.rule_id

        blob_id = store.save_blob(
            raw_text=output,
            raw_tokens=raw_tokens,
            command_sig=command_sig,
            tool_name=tool_name,
        )

        saved_tokens = max(0, raw_tokens - best_tokens)
        saved_ratio = saved_tokens / raw_tokens if raw_tokens > 0 else 0.0

        if saved_tokens < _MIN_SAVED_TOKENS or saved_ratio < _MIN_SAVED_RATIO:
            store.record_event(
                session_id=session_id,
                repo_id=repo_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name=best_filter,
                engine="passthrough",
                raw_tokens=raw_tokens,
                out_tokens=raw_tokens,
                duration_ms=dur_ms,
                blob_id=blob_id,
                rule_id=rule_id,
            )
            store.save_run(
                tool_call_id=tool_call_id,
                session_id=session_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name=best_filter,
                engine="passthrough",
                raw_tokens=raw_tokens,
                det_tokens=best_tokens,
                out_tokens=raw_tokens,
                exit_code=exit_code,
                duration_ms=dur_ms,
                blob_id=blob_id,
                rule_id=rule_id,
                det_text=best_text,
            )
            sys.stdout.write(output)
            sys.stdout.flush()
            return exit_code

        card = format_savings_card(raw_tokens, best_tokens, blob_id)
        final_text = f"{best_text}\n{card}\n"
        final_tokens = count_tokens(final_text)
        if final_tokens >= raw_tokens:
            store.record_event(
                session_id=session_id,
                repo_id=repo_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name=best_filter,
                engine="passthrough",
                raw_tokens=raw_tokens,
                out_tokens=raw_tokens,
                duration_ms=dur_ms,
                blob_id=blob_id,
                rule_id=rule_id,
            )
            store.save_run(
                tool_call_id=tool_call_id,
                session_id=session_id,
                tool_name=tool_name,
                command_sig=command_sig,
                raw_command=raw_command,
                filter_name=best_filter,
                engine="passthrough",
                raw_tokens=raw_tokens,
                det_tokens=best_tokens,
                out_tokens=raw_tokens,
                exit_code=exit_code,
                duration_ms=dur_ms,
                blob_id=blob_id,
                rule_id=rule_id,
                det_text=best_text,
            )
            sys.stdout.write(output)
            sys.stdout.flush()
            return exit_code

        store.record_event(
            session_id=session_id,
            repo_id=repo_id,
            tool_name=tool_name,
            command_sig=command_sig,
            raw_command=raw_command,
            filter_name=best_filter,
            engine=engine,
            raw_tokens=raw_tokens,
            out_tokens=final_tokens,
            duration_ms=dur_ms,
            blob_id=blob_id,
            rule_id=rule_id,
        )
        store.save_run(
            tool_call_id=tool_call_id,
            session_id=session_id,
            tool_name=tool_name,
            command_sig=command_sig,
            raw_command=raw_command,
            filter_name=best_filter,
            engine=engine,
            raw_tokens=raw_tokens,
            det_tokens=best_tokens,
            out_tokens=final_tokens,
            exit_code=exit_code,
            duration_ms=dur_ms,
            blob_id=blob_id,
            rule_id=rule_id,
            det_text=best_text,
        )
        sys.stdout.write(final_text)
        sys.stdout.flush()
        return exit_code
    except Exception:  # noqa: BLE001 - strict fail-open
        sys.stdout.write(output)
        sys.stdout.flush()
        return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TokenWise command wrapper")
    parser.add_argument("--tool-call-id", default="")
    parser.add_argument("--session-id", default="default")
    parser.add_argument("--repo-root", default="")
    parser.add_argument("--tool-name", default="run_command")
    parser.add_argument("--cmd-b64", required=True)
    args = parser.parse_args(argv)

    raw_command = base64.b64decode(args.cmd_b64.encode("ascii")).decode("utf-8", errors="replace")
    root = resolve_repo_root(args.repo_root or None)
    return run_wrapped(
        raw_command=raw_command,
        tool_call_id=args.tool_call_id,
        session_id=args.session_id,
        repo_root=root,
        tool_name=args.tool_name,
    )


if __name__ == "__main__":
    raise SystemExit(main())
