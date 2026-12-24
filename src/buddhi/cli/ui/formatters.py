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
    global_db: Path,
    seed_stats: Mapping[str, Any],
    migration_imported: int,
    migration_removed: int,
    migration_preserved: int,
    migration_malformed: int,
    migration_warnings: Sequence[str] | None = None,
    graph_summary: Mapping[str, Any] | None = None,
    embeddings_note: str | None = None,
    console: Console | None = None,
) -> None:
    """Render a structured summary for `buddhi init` following v1.1.0 styling."""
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
        "Global DB",
        f"{global_db} (seeded={seed_stats.get('seeded', 0)}, "
        f"skipped={seed_stats.get('skipped', 0)})",
    )
    table.add_row(
        "Migration",
        f"{migration_imported} imported, {migration_removed} removed, "
        f"{migration_preserved} preserved, {migration_malformed} malformed skipped",
    )
    if graph_summary is not None:
        table.add_row(
            "Code Graph",
            f"{int(graph_summary.get('nodes', 0)):,} nodes, "
            f"{int(graph_summary.get('edges', 0)):,} edges",
        )
    else:
        table.add_row("Code Graph", "[dim]skipped (--no-graph)[/dim]")
    table.add_row(
        "Agent Harness",
        ".agents/rules/buddhi-mcp.md, hooks, mcp_config.json",
    )

    target.print(table)
    target.print()

    if migration_warnings:
        target.print("[bold yellow]Modernization & Migrations:[/bold yellow]")
        for notice in migration_warnings:
            target.print(f"  {symbols['arrow']} {notice}")
        target.print()

    if embeddings_note:
        target.print(f" {symbols['info']} [cyan]{embeddings_note}[/cyan]\n")

    next_step_text = Text()
    next_step_text.append("Open this codebase in ", style="white")
    next_step_text.append("Google Antigravity", style="bold cyan")
    next_step_text.append(" and try:\n", style="white")
    next_step_text.append("  1. ", style="dim")
    next_step_text.append("/plan", style="bold yellow")
    next_step_text.append(" or ", style="dim")
    next_step_text.append("/grill-me", style="bold yellow")
    next_step_text.append(" - native planning powered by BuddhiAI MCP\n", style="dim")
    next_step_text.append("  2. ", style="dim")
    next_step_text.append("buddhi doctor", style="bold yellow")
    next_step_text.append("     - verify global DB, project setup, and LiteRT-LM\n", style="dim")
    next_step_text.append("  3. ", style="dim")
    next_step_text.append("buddhi capabilities list", style="bold yellow")
    next_step_text.append(" - inspect the seeded capability graph", style="dim")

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


def print_capabilities_table(
    nodes: Sequence[Any],
    console: Console | None = None,
) -> None:
    """Render capability nodes as a compact Rich table."""
    target = console if console is not None else Console()
    if not nodes:
        print_status("No capabilities found.", status="info", console=target)
        return

    table = Table(
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=False,
        pad_edge=False,
    )
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Tokens", style="green", justify="right", no_wrap=True)
    table.add_column("Summary", style="white")

    for n in nodes:
        table.add_row(n.id, f"{n.estimated_tokens:,}", n.summary)

    target.print(table)
    target.print(f"\n[dim]{len(nodes)} capability node(s)[/dim]")


def print_capability_search_results(
    query: str,
    results: Sequence[Mapping[str, Any]],
    console: Console | None = None,
) -> None:
    """Render search results as a Rich table."""
    target = console if console is not None else Console()
    if not results:
        print_status(
            f"No capabilities matched query: [cyan]{query}[/cyan]",
            status="info",
            console=target,
        )
        return

    table = Table(
        title=f"Search: {query}",
        title_justify="left",
        title_style="bold cyan",
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        expand=False,
        pad_edge=False,
    )
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Score", style="yellow", justify="right", no_wrap=True)
    table.add_column("Tokens", style="green", justify="right", no_wrap=True)
    table.add_column("Summary", style="white")

    for item in results:
        score = item.get("score")
        score_str = f"{float(score):.3f}" if isinstance(score, (int, float)) else "-"
        tokens = item.get("est_tokens", item.get("estimated_tokens", 0))
        table.add_row(
            str(item.get("id", "")),
            score_str,
            f"{int(tokens):,}",
            str(item.get("summary", "")),
        )

    target.print(table)
