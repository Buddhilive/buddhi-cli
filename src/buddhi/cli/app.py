"""Typer CLI root app for BuddhiAI CLI v2.0.0 (`buddhi`)."""

from __future__ import annotations

import typer

from buddhi.cli.cmd_capabilities import cap_app, cap_tui
from buddhi.cli.cmd_doctor import doctor_command
from buddhi.cli.cmd_generate import generate_command
from buddhi.cli.cmd_init import init_command
from buddhi.cli.cmd_mcp import mcp_command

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
    app()


if __name__ == "__main__":
    main()
