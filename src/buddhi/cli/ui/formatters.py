"""Terminal presentation and formatted output helpers for BuddhiAI CLI."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text


def _can_encode(char: str, console: Console) -> bool:
    """Check if the console's target encoding can encode the given character."""
    encoding = getattr(console.file, "encoding", None) or console.encoding
    if not encoding:
        return False
    try:
        char.encode(encoding)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def get_symbols(console: Console) -> dict[str, str]:
    """Return symbols appropriate for the console's encoding capability."""
    if _can_encode("\u2713", console):
        return {
            "ok": "[bold green]\u2713[/bold green]",
            "warn": "[bold yellow]![/bold yellow]",
            "error": "[bold red]\u2717[/bold red]",
            "info": "[bold cyan]i[/bold cyan]",
            "bullet": "[dim]\u2022[/dim]",
            "arrow": "[cyan]\u2192[/cyan]",
        }
    return {
        "ok": "[bold green][done][/bold green]",
        "warn": "[bold yellow][!][/bold yellow]",
        "error": "[bold red][error][/bold red]",
        "info": "[bold cyan][info][/bold cyan]",
        "bullet": "[dim]*[/dim]",
        "arrow": "[cyan]->[/cyan]",
    }


def print_status(
    message: str,
    status: str = "ok",
    console: Console | None = None,
) -> None:
    """Print a styled status line with standardized icons."""
    target = console if console is not None else Console()
    symbols = get_symbols(target)
    icon = symbols.get(status, " ")
    target.print(f" {icon} {message}")


def print_init_summary(
    root: Path,
    copied: int,
    updated: int,
    skipped: int,
    removed: int,
    preserved: int,
    skills_count: int = 0,
    agents_count: int = 0,
    warnings: Sequence[str] | None = None,
    graph_summary: Mapping[str, Any] | None = None,
    minimal: bool = False,
    console: Console | None = None,
) -> None:
    """Render a structured summary for `buddhi init`."""
    target = console if console is not None else Console()
    symbols = get_symbols(target)

    target.print(
        f"{symbols['ok']} [bold white]Initialized project:[/bold white] [cyan]{root}[/cyan]\n"
    )

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=False,
        pad_edge=False,
    )
    table.add_column("Component", style="bold", min_width=18)
    table.add_column("Status / Metrics", style="green")

    table.add_row(
        "Bootstrap Files",
        f"{copied} copied, {updated} updated, {skipped} skipped",
    )
    table.add_row(
        "Cleanup",
        f"{removed} removed, {preserved} preserved",
    )
    agents_label = f"{agents_count} agent(s) (minimal)" if minimal else f"{agents_count} agents"
    table.add_row(
        "Agent Harness",
        f"{skills_count} skills, {agents_label}, .agents/rules/buddhi.md, hooks, mcp_config.json",
    )
    if graph_summary is not None:
        table.add_row(
            "Code Graph",
            f"{int(graph_summary.get('nodes', 0)):,} nodes, "
            f"{int(graph_summary.get('edges', 0)):,} edges",
        )
    else:
        table.add_row("Code Graph", "[dim]skipped (--no-graph)[/dim]")

    target.print(table)
    target.print()

    if warnings:
        target.print("[bold yellow]Notes & Migrations:[/bold yellow]")
        for notice in warnings:
            target.print(f"  {symbols['arrow']} {notice}")
        target.print()

    next_step_text = Text()
    next_step_text.append("Open this codebase in ", style="white")
    next_step_text.append("Google Antigravity", style="bold cyan")
    next_step_text.append(" and try:\n", style="white")
    next_step_text.append("  1. ", style="dim")
    next_step_text.append("/plan", style="bold yellow")
    next_step_text.append(" or ", style="dim")
    next_step_text.append("/grill-me", style="bold yellow")
    next_step_text.append(" - native planning aligned with BuddhiAI skills\n", style="dim")
    next_step_text.append("  2. ", style="dim")
    next_step_text.append("buddhi doctor", style="bold yellow")
    next_step_text.append(
        "     - verify .agents/, code graph, TokenWise, and LiteRT-LM\n", style="dim"
    )
    next_step_text.append("  3. ", style="dim")
    next_step_text.append("buddhi tokenwise report", style="bold yellow")
    next_step_text.append(" - inspect output compression savings", style="dim")

    target.print(
        Panel(
            next_step_text,
            title="[bold green]Next Steps[/bold green]",
            border_style="green",
            padding=(0, 1),
        )
    )


def print_generate_summary(
    summary: Mapping[str, Any],
    console: Console | None = None,
) -> None:
    """Render a styled summary table for `buddhi generate`."""
    target = console if console is not None else Console()
    symbols = get_symbols(target)

    target.print(
        f"{symbols['ok']} [bold white]Code graph built:[/bold white] "
        f"[cyan]{summary.get('db_path', '')}[/cyan]\n"
    )

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=False,
        pad_edge=False,
    )
    table.add_column("Metric", style="bold", min_width=16)
    table.add_column("Value", style="green")

    table.add_row("Mode", str(summary.get("mode", "full")))
    table.add_row("Files Indexed", f"{int(summary.get('files_parsed', 0)):,}")
    table.add_row("Nodes", f"{int(summary.get('nodes', 0)):,}")
    table.add_row("Edges", f"{int(summary.get('edges', 0)):,}")
    table.add_row("Communities", f"{int(summary.get('communities', 0)):,}")
    table.add_row("Database", str(summary.get("db_path", "")))

    target.print(table)
