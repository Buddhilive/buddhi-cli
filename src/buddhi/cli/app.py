"""Typer CLI root app for BuddhiAI CLI v2.0.0 (`buddhi`)."""

from __future__ import annotations

import sys
import time

import typer

from buddhi.cli.cmd_capabilities import cap_app, cap_tui
from buddhi.cli.cmd_doctor import doctor_command
from buddhi.cli.cmd_generate import generate_command
from buddhi.cli.cmd_init import init_command
from buddhi.cli.cmd_mcp import mcp_command
from buddhi.cli.cmd_metrics import metrics_app
from buddhi.cli.cmd_tokenwise import tokenwise_app

app = typer.Typer(
    name="buddhi",
    help="BuddhiAI CLI v2.0.0 — Unified Capability Subgraph Retrieval & State Gating.",
    no_args_is_help=True,
)

app.command("init")(init_command)
app.command("generate")(generate_command)
app.command("doctor")(doctor_command)
app.command("mcp")(mcp_command)
app.command("tui")(cap_tui)
app.add_typer(cap_app, name="capabilities")
app.add_typer(metrics_app, name="metrics")
app.add_typer(tokenwise_app, name="tokenwise")

_TRACKED_COMMANDS: frozenset[str] = frozenset(
    {"init", "generate", "capabilities", "doctor", "mcp", "tui"}
)


def _extract_cli_command(argv: list[str]) -> tuple[str | None, str | None]:
    """Extract (command, subaction) from argv, skipping help/version/metrics."""
    tokens = [tok for tok in argv if tok]
    if not tokens:
        return None, None
    if any(tok in {"-h", "--help", "-V", "--version"} for tok in tokens):
        return None, None
    positional = [tok for tok in tokens if not tok.startswith("-")]
    if not positional:
        return None, None
    cmd = positional[0]
    if cmd not in _TRACKED_COMMANDS:
        return None, None
    action = positional[1] if cmd == "capabilities" and len(positional) > 1 else None
    return cmd, action


def version_callback(value: bool) -> None:
    """Print banner and version then exit eagerly."""
    if value:
        from buddhi.cli.ui import print_banner

        print_banner()
        raise typer.Exit()


@app.callback()
def _root_callback(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show BuddhiAI CLI version and banner, then exit.",
        callback=version_callback,
        is_eager=True,
    ),
) -> None:
    """BuddhiAI CLI v2.0.0 — Unified Capability Subgraph Retrieval & State Gating."""


def main() -> None:
    cmd, action = _extract_cli_command(sys.argv[1:])
    t0 = time.perf_counter_ns()
    status = "ok"
    error_code: str | None = None
    try:
        app()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
        if code != 0:
            status = "error"
            error_code = f"exit_{code}"
        raise
    except Exception as exc:
        status = "error"
        error_code = type(exc).__name__
        raise
    finally:
        if cmd is not None:
            from buddhi.core.paths import compute_repo_id, resolve_repo_root
            from buddhi.metrics import record_event

            try:
                repo_id = compute_repo_id(resolve_repo_root())
            except Exception:
                repo_id = ""
            record_event(
                source="cli",
                tool_or_cmd=cmd,
                action=action,
                repo_id=repo_id,
                duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
                status=status,
                error_code=error_code,
            )


if __name__ == "__main__":
    main()
