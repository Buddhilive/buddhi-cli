"""Typer CLI sub-app: `buddhi metrics`."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from buddhi.cli.ui import print_status
from buddhi.core.config import load_config
from buddhi.metrics import MetricsStore, is_duckdb_available

console = Console()
err_console = Console(stderr=True)

metrics_app = typer.Typer(
    help="Inspect DuckDB capability graph & tool invocation analytics.",
    invoke_without_command=True,
)


def _open_store(metrics_db: Path | None = None) -> MetricsStore:
    cfg = load_config(metrics_db=metrics_db)
    return MetricsStore(
        cfg.metrics_db,
        spool_path=cfg.metrics_spool,
        retention_days=cfg.metrics_retention_days,
    )


def _print_rich_summary(store: MetricsStore, *, days: int | None, repo_id: str | None) -> None:
    overview = store.query_overview(days=days, repo_id=repo_id)
    caps = store.query_top_capabilities(days=days, repo_id=repo_id, limit=15)
    tools = store.query_tools_cli(days=days, repo_id=repo_id)

    kpi = Table(title="Buddhi Metrics Summary", show_header=True)
    kpi.add_column("Metric", style="cyan")
    kpi.add_column("Value", justify="right")
    kpi.add_row("Total invocations", str(overview["total_events"]))
    kpi.add_row("MCP / CLI", f"{overview['mcp_events']} / {overview['cli_events']}")
    kpi.add_row("Errors", str(overview["error_events"]))
    kpi.add_row(
        "Avg / P95 latency (ms)",
        f"{overview['avg_duration_ms']:.1f} / {overview['p95_duration_ms']:.1f}",
    )
    kpi.add_row("Estimated tokens", f"{overview['total_tokens']:,}")
    kpi.add_row("Gated capabilities", str(overview["total_gated"]))
    kpi.add_row("Unique capabilities touched", str(overview["unique_capabilities"]))
    kpi.add_row("Unique repos", str(overview["unique_repos"]))
    console.print(kpi)

    if caps:
        cap_tbl = Table(title="Top Capabilities", show_header=True)
        cap_tbl.add_column("Capability", style="green")
        cap_tbl.add_column("Type")
        cap_tbl.add_column("Matched", justify="right")
        cap_tbl.add_column("Loaded", justify="right")
        cap_tbl.add_column("Dep", justify="right")
        cap_tbl.add_column("Gated", justify="right")
        cap_tbl.add_column("Total", justify="right")
        for c in caps:
            cap_tbl.add_row(
                c["cap_name"],
                c["cap_type"],
                str(c["matched"]),
                str(c["loaded"]),
                str(c["dependency"]),
                str(c["gated"]),
                str(c["total"]),
            )
        console.print(cap_tbl)

    if tools:
        tool_tbl = Table(title="Tools & CLI", show_header=True)
        tool_tbl.add_column("Source")
        tool_tbl.add_column("Tool / Command", style="cyan")
        tool_tbl.add_column("Action")
        tool_tbl.add_column("Count", justify="right")
        tool_tbl.add_column("Avg ms", justify="right")
        tool_tbl.add_column("Errors", justify="right")
        for t in tools:
            tool_tbl.add_row(
                t["source"],
                t["tool_or_cmd"],
                t["action"] or "-",
                str(t["count"]),
                f"{t['avg_ms']:.1f}",
                str(t["errors"]),
            )
        console.print(tool_tbl)


@metrics_app.callback()
def metrics_main(
    ctx: typer.Context,
    days: int = typer.Option(30, "--days", help="Lookback window in days (0 = all time)."),
    repo: str = typer.Option("all", "--repo", help="Filter by 12-hex repo ID or 'all'."),
    as_json: bool = typer.Option(False, "--json", help="Print JSON summary instead of TUI."),
    metrics_db: Path | None = typer.Option(  # noqa: B008
        None, "--metrics-db", help="Override metrics.duckdb path."
    ),
) -> None:
    """Launch the tabbed Textual analytics TUI (Rich fallback if textual is absent)."""
    if ctx.invoked_subcommand is not None:
        return

    store = _open_store(metrics_db)
    days_arg = days if days > 0 else None
    repo_arg = repo if repo != "all" else None

    if not is_duckdb_available():
        msg = (
            "DuckDB is not installed. Install with: uv sync --extra metrics "
            "(or pip install 'buddhi-ai[metrics]')."
        )
        if as_json:
            typer.echo(json.dumps({"duckdb_available": False, "message": msg}, indent=2))
            raise typer.Exit(1)
        print_status(msg, status="warn", console=err_console)
        raise typer.Exit(1)

    if as_json:
        payload = {
            "status": store.status(),
            "overview": store.query_overview(days=days_arg, repo_id=repo_arg),
            "top_capabilities": store.query_top_capabilities(days=days_arg, repo_id=repo_arg),
            "queries": store.query_queries(days=days_arg, repo_id=repo_arg),
            "tools_cli": store.query_tools_cli(days=days_arg, repo_id=repo_arg),
        }
        typer.echo(json.dumps(payload, indent=2))
        return

    try:
        from buddhi.cli.tui_metrics import run_metrics_tui
    except ImportError:
        print_status(
            "Textual is not installed; showing Rich summary "
            "(install with: uv sync --extra tui).",
            status="warn",
            console=err_console,
        )
        _print_rich_summary(store, days=days_arg, repo_id=repo_arg)
        return

    run_metrics_tui(store, initial_days=days, initial_repo=repo)


@metrics_app.command("status")
def metrics_status(
    metrics_db: Path | None = typer.Option(  # noqa: B008
        None, "--metrics-db", help="Override metrics.duckdb path."
    ),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Show DuckDB metrics path, row counts, and pending spool backlog."""
    store = _open_store(metrics_db)
    info = store.status()
    if as_json:
        typer.echo(json.dumps(info, indent=2))
        return
    tbl = Table(title="Metrics Store Status", show_header=False)
    tbl.add_column("Field", style="cyan")
    tbl.add_column("Value")
    for k, v in info.items():
        tbl.add_row(k, str(v))
    console.print(tbl)


@metrics_app.command("prune")
def metrics_prune(
    days: int = typer.Option(..., "--days", min=1, help="Delete events older than N days."),
    metrics_db: Path | None = typer.Option(  # noqa: B008
        None, "--metrics-db", help="Override metrics.duckdb path."
    ),
) -> None:
    """Delete metric events older than N days."""
    if not is_duckdb_available():
        print_status(
            "DuckDB is not installed. Install with: uv sync --extra metrics.",
            status="warn",
            console=err_console,
        )
        raise typer.Exit(1)
    store = _open_store(metrics_db)
    deleted = store.prune(days)
    print_status(
        f"Pruned [green]{deleted}[/green] event(s) older than {days} day(s).",
        status="ok",
        console=console,
    )


@metrics_app.command("export")
def metrics_export(
    fmt: str = typer.Option("json", "--format", help="Output format: json or csv."),
    days: int = typer.Option(0, "--days", help="Lookback window in days (0 = all time)."),
    repo: str = typer.Option("all", "--repo", help="Filter by 12-hex repo ID or 'all'."),
    limit: int = typer.Option(10_000, "--limit", min=1, help="Maximum rows to export."),
    output: Path | None = typer.Option(  # noqa: B008
        None, "--output", "-o", help="Write export to file path."
    ),
    metrics_db: Path | None = typer.Option(  # noqa: B008
        None, "--metrics-db", help="Override metrics.duckdb path."
    ),
) -> None:
    """Export metric events as JSON or CSV."""
    if not is_duckdb_available():
        print_status(
            "DuckDB is not installed. Install with: uv sync --extra metrics.",
            status="warn",
            console=err_console,
        )
        raise typer.Exit(1)
    if fmt.lower() not in {"json", "csv"}:
        print_status(
            f"Unsupported format {fmt!r}. Use json or csv.",
            status="error",
            console=err_console,
        )
        raise typer.Exit(1)
    store = _open_store(metrics_db)
    data = store.export_events(
        fmt=fmt,
        days=days if days > 0 else None,
        repo_id=repo if repo != "all" else None,
        limit=limit,
    )
    if output is not None:
        out_path = output.expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(data, encoding="utf-8")
        print_status(f"Exported metrics to [cyan]{out_path}[/cyan]", status="ok", console=console)
    else:
        typer.echo(data)
