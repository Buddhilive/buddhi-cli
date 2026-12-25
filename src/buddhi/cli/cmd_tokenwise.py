"""Typer CLI commands for TokenWise (`buddhi tokenwise ...`)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import typer
from rich.console import Console

from buddhi.core.paths import resolve_repo_root
from buddhi.tokenwise.evolve import disable_rule, evolve_rules, list_rules, rollback_rule
from buddhi.tokenwise.report import build_report_data, render_report_text
from buddhi.tokenwise.store import TokenWiseStore, tokenwise_db_path

tokenwise_app = typer.Typer(
    name="tokenwise",
    help="TokenWise token saving, recall, metrics report, and self-evolving rules.",
    no_args_is_help=True,
)
rules_app = typer.Typer(
    name="rules",
    help="Inspect, disable, or roll back learned TokenWise filter rules.",
    no_args_is_help=True,
)
tokenwise_app.add_typer(rules_app, name="rules")

console = Console()


def _open_store(cwd: Path | None) -> TokenWiseStore:
    root = resolve_repo_root(cwd)
    return TokenWiseStore(tokenwise_db_path(root))


_CWD_OPTION = typer.Option(None, "--cwd", help="Repository root override.")


@tokenwise_app.command("report")
def report_command(
    days: int | None = typer.Option(None, "--days", help="Limit report to last N days."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """Show cumulative and per-command token savings metrics."""
    store = _open_store(cwd)
    data = build_report_data(store, days=days)
    if as_json:
        typer.echo(json.dumps(data, indent=2))
    else:
        typer.echo(render_report_text(data))


@tokenwise_app.command("recall")
def recall_command(
    blob_id: str = typer.Argument(..., help="Recall blob ID (full or prefix)."),
    query: str | None = typer.Option(
        None, "--query", "-q", help="Optional regex/substring filter."
    ),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """Retrieve the full original output saved before trimming."""
    store = _open_store(cwd)
    blob = store.get_blob(blob_id)
    if blob is None:
        console.print(f"[red]Blob not found:[/red] {blob_id}")
        raise typer.Exit(code=1)
    text = str(blob["raw_text"])
    if query:
        try:
            pattern = re.compile(query, re.IGNORECASE)
            matches = [ln for ln in text.splitlines() if pattern.search(ln)]
        except re.error:
            low = query.lower()
            matches = [ln for ln in text.splitlines() if low in ln.lower()]
        text = "\n".join(matches) if matches else f"(no lines matched query: {query})"
    typer.echo(text)


@tokenwise_app.command("evolve")
def evolve_command(
    min_samples: int = typer.Option(3, "--min-samples", help="Minimum events per signature."),
    no_gemma: bool = typer.Option(False, "--no-gemma", help="Use heuristic learning only."),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """Analyze logged outputs and activate validated learned filter rules."""
    store = _open_store(cwd)
    outcomes = evolve_rules(store, min_samples=min_samples, use_gemma=not no_gemma)
    typer.echo(json.dumps(outcomes, indent=2))


@rules_app.command("list")
def rules_list_command(
    sig: str | None = typer.Option(None, "--sig", help="Filter by command signature."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON output."),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """List learned TokenWise rules (active and historical versions)."""
    store = _open_store(cwd)
    rules = list_rules(store, command_sig=sig)
    if as_json:
        typer.echo(json.dumps([r.to_dict() for r in rules], indent=2))
        return
    if not rules:
        typer.echo("No learned rules yet.")
        return
    for r in rules:
        flag = "ACTIVE" if r.active else "inactive"
        typer.echo(
            f"{r.rule_id}  v{r.version}  [{flag}]  {r.command_sig}  "
            f"origin={r.origin}  avg_red={r.avg_reduction * 100:.1f}%  samples={r.sample_count}"
        )


@rules_app.command("disable")
def rules_disable_command(
    rule_id: str = typer.Argument(..., help="Rule ID to disable."),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """Disable a learned rule by ID."""
    store = _open_store(cwd)
    if not disable_rule(store, rule_id):
        console.print(f"[red]Rule not found:[/red] {rule_id}")
        raise typer.Exit(code=1)
    typer.echo(f"Disabled {rule_id}")


@rules_app.command("rollback")
def rules_rollback_command(
    command_sig: str = typer.Argument(..., help="Command signature to roll back."),
    cwd: Path | None = _CWD_OPTION,
) -> None:
    """Roll back the active rule for a command signature to the previous version."""
    store = _open_store(cwd)
    restored = rollback_rule(store, command_sig)
    if restored is None:
        typer.echo(f"Deactivated active rule for `{command_sig}` (no previous version to restore).")
        return
    typer.echo(f"Rolled back `{command_sig}` to {restored.rule_id} (v{restored.version}).")
