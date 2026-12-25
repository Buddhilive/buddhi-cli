"""Typer CLI command: `buddhi doctor` (read-only installation & environment diagnostics)."""

from __future__ import annotations

import json
import shutil
import sqlite3
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import typer
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.ui import render_banner
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.config import BuddhiConfig, load_config
from buddhi.core.paths import code_graph_db_path, resolve_repo_root
from buddhi.core.security import ValidationError, validate_loopback_http_url

Status = Literal["pass", "warn", "fail"]
Group = Literal["global", "project", "litert"]

_GROUP_TITLES: dict[Group, str] = {
    "global": "Global Capability Graph",
    "project": "Project Installation",
    "litert": "LiteRT-LM (Recommended)",
}


@dataclass(slots=True)
class CheckResult:
    """Result of a single read-only diagnostic check."""

    group: Group
    id: str
    label: str
    status: Status
    detail: str
    fix: str | None = None


def _extract_hook_scripts(hooks_data: dict[str, Any]) -> list[str]:
    """Collect relative or absolute `.py` hook script paths referenced in hooks.json."""
    import shlex

    scripts: list[str] = []
    hooks_root = hooks_data.get("hooks")
    if not isinstance(hooks_root, dict):
        return scripts
    for entries in hooks_root.values():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            nested = entry.get("hooks")
            if not isinstance(nested, list):
                continue
            for hook in nested:
                if not isinstance(hook, dict):
                    continue
                cmd = hook.get("command")
                if not isinstance(cmd, str):
                    continue
                try:
                    parts = shlex.split(cmd, posix=False)
                except ValueError:
                    parts = cmd.strip().split()
                for raw_part in parts:
                    part = raw_part.strip().strip('"').strip("'")
                    norm = part.replace("\\", "/")
                    if norm.endswith(".py") and (norm.startswith("hooks/") or "/hooks/" in norm):
                        scripts.append(part)
    # Preserve order while deduplicating
    return list(dict.fromkeys(scripts))


def _check_global(repo_root: Path, cfg: BuddhiConfig) -> list[CheckResult]:
    results: list[CheckResult] = []
    db_path = cfg.capabilities_db
    init_fix = f"Run: buddhi init --repo {repo_root}"

    if not db_path.is_file():
        results.append(
            CheckResult(
                group="global",
                id="global_db_exists",
                label="Global DB file",
                status="fail",
                detail=f"Missing: {db_path}",
                fix=init_fix,
            )
        )
        return results

    results.append(
        CheckResult(
            group="global",
            id="global_db_exists",
            label="Global DB file",
            status="pass",
            detail=str(db_path),
        )
    )

    try:
        store = CapabilityStore(db_path, read_only=True)
        integrity = store.validate_integrity()
    except (sqlite3.Error, OSError) as exc:
        results.append(
            CheckResult(
                group="global",
                id="global_db_integrity",
                label="Global DB integrity",
                status="fail",
                detail=f"Database error: {exc}",
                fix=f"Back up and remove {db_path}, then run: buddhi init --repo {repo_root}",
            )
        )
        return results

    if integrity.get("ok"):
        results.append(
            CheckResult(
                group="global",
                id="global_db_integrity",
                label="Global DB integrity",
                status="pass",
                detail=f"quick_check={integrity.get('quick_check', 'ok')}",
            )
        )
    else:
        results.append(
            CheckResult(
                group="global",
                id="global_db_integrity",
                label="Global DB integrity",
                status="fail",
                detail=f"quick_check={integrity.get('quick_check', 'unknown')}",
                fix=f"Back up and remove {db_path}, then run: buddhi init --repo {repo_root}",
            )
        )

    cap_count = int(integrity.get("capabilities", 0))
    edge_count = int(integrity.get("edges", 0))
    res_count = int(integrity.get("resources", 0))
    emb_count = int(integrity.get("embeddings", 0))
    counts_detail = (
        f"{cap_count} capabilities, {edge_count} edges, "
        f"{res_count} resources, {emb_count} embeddings"
    )
    if cap_count > 0:
        results.append(
            CheckResult(
                group="global",
                id="global_catalog_seeded",
                label="Capability catalog",
                status="pass",
                detail=counts_detail,
            )
        )
    else:
        results.append(
            CheckResult(
                group="global",
                id="global_catalog_seeded",
                label="Capability catalog",
                status="warn",
                detail=f"Empty catalog ({counts_detail})",
                fix="Run: buddhi capabilities seed",
            )
        )

    return results


def _check_project(repo_root: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    agents_dir = repo_root / ".agents"
    init_fix = f"Run: buddhi init --repo {repo_root}"

    # 1. Master rule
    rule_path = agents_dir / "rules" / "buddhi-mcp.md"
    if rule_path.is_file() and rule_path.stat().st_size > 0:
        results.append(
            CheckResult(
                group="project",
                id="project_rule",
                label="Master rule",
                status="pass",
                detail=str(rule_path.relative_to(repo_root)),
            )
        )
    else:
        results.append(
            CheckResult(
                group="project",
                id="project_rule",
                label="Master rule",
                status="fail",
                detail="Missing or empty .agents/rules/buddhi-mcp.md",
                fix=init_fix,
            )
        )

    # 2. Hooks config & referenced scripts
    hooks_path = agents_dir / "hooks.json"
    if not hooks_path.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_hooks",
                label="Hooks config",
                status="fail",
                detail="Missing .agents/hooks.json",
                fix=init_fix,
            )
        )
    else:
        try:
            hooks_data = json.loads(hooks_path.read_text(encoding="utf-8"))
            if not isinstance(hooks_data, dict):
                raise ValueError("hooks.json must be a JSON object")
        except (OSError, ValueError) as exc:
            results.append(
                CheckResult(
                    group="project",
                    id="project_hooks",
                    label="Hooks config",
                    status="fail",
                    detail=f"Invalid .agents/hooks.json: {exc}",
                    fix=init_fix,
                )
            )
        else:
            scripts = _extract_hook_scripts(hooks_data)
            missing = [
                s
                for s in scripts
                if not (Path(s) if Path(s).is_absolute() else (agents_dir / s)).is_file()
            ]
            if missing:
                results.append(
                    CheckResult(
                        group="project",
                        id="project_hooks",
                        label="Hooks config",
                        status="warn",
                        detail=f"Missing hook script(s): {', '.join(missing)}",
                        fix=init_fix,
                    )
                )
            else:
                results.append(
                    CheckResult(
                        group="project",
                        id="project_hooks",
                        label="Hooks config",
                        status="pass",
                        detail=f".agents/hooks.json ({len(scripts)} script(s) verified)",
                    )
                )

    # 3. MCP config
    mcp_path = agents_dir / "mcp_config.json"
    if not mcp_path.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_mcp_config",
                label="MCP config",
                status="fail",
                detail="Missing .agents/mcp_config.json",
                fix=init_fix,
            )
        )
    else:
        try:
            mcp_data = json.loads(mcp_path.read_text(encoding="utf-8"))
            if not isinstance(mcp_data, dict):
                raise ValueError("mcp_config.json must be a JSON object")
            servers = mcp_data.get("mcpServers")
            buddhi_entry = servers.get("buddhi") if isinstance(servers, dict) else None
            if (
                not isinstance(buddhi_entry, dict)
                or not buddhi_entry.get("command")
                or not isinstance(buddhi_entry.get("args"), list)
            ):
                raise ValueError("missing valid mcpServers.buddhi command/args")
        except (OSError, ValueError) as exc:
            results.append(
                CheckResult(
                    group="project",
                    id="project_mcp_config",
                    label="MCP config",
                    status="fail",
                    detail=f"Invalid .agents/mcp_config.json: {exc}",
                    fix=init_fix,
                )
            )
        else:
            results.append(
                CheckResult(
                    group="project",
                    id="project_mcp_config",
                    label="MCP config",
                    status="pass",
                    detail=".agents/mcp_config.json (mcpServers.buddhi configured)",
                )
            )

    # 4. Per-repo code graph DB
    graph_db = code_graph_db_path(repo_root)
    gen_fix = f"Run: buddhi generate {repo_root}"
    if not graph_db.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_code_graph",
                label="Code graph DB",
                status="fail",
                detail=f"Missing: {graph_db}",
                fix=gen_fix,
            )
        )
    else:
        try:
            conn = CodeGraphStore(graph_db)._connect(read_only=True)
            try:
                qc = conn.execute("PRAGMA quick_check;").fetchone()
                qc_val = str(qc[0]) if qc else "unknown"
                if qc_val != "ok":
                    results.append(
                        CheckResult(
                            group="project",
                            id="project_code_graph",
                            label="Code graph DB",
                            status="fail",
                            detail=f"quick_check={qc_val}",
                            fix=gen_fix,
                        )
                    )
                else:
                    nodes = int(conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0])
                    edges = int(conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0])
                    if nodes > 0:
                        results.append(
                            CheckResult(
                                group="project",
                                id="project_code_graph",
                                label="Code graph DB",
                                status="pass",
                                detail=f"{nodes} nodes, {edges} edges",
                            )
                        )
                    else:
                        results.append(
                            CheckResult(
                                group="project",
                                id="project_code_graph",
                                label="Code graph DB",
                                status="warn",
                                detail="Empty graph (0 nodes, 0 edges)",
                                fix=gen_fix,
                            )
                        )
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            results.append(
                CheckResult(
                    group="project",
                    id="project_code_graph",
                    label="Code graph DB",
                    status="fail",
                    detail=f"Database error: {exc}",
                    fix=gen_fix,
                )
            )

    return results


def _probe_litert_endpoint(cfg: BuddhiConfig) -> tuple[bool, str]:
    """Safely probe the local LiteRT-LM loopback HTTP endpoint without proxies or redirects."""
    try:
        scheme, loopback_ip, port = validate_loopback_http_url(cfg.litert_base_url)
    except ValidationError as exc:
        return False, f"URL rejected: {exc.message}"

    host_part = f"[{loopback_ip}]" if ":" in loopback_ip else loopback_ip
    url = f"{scheme}://{host_part}:{port}/v1/models"
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
            raise urllib.error.HTTPError(newurl, code, "redirects forbidden", headers, fp)

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    timeout = max(cfg.litert_connect_timeout, cfg.litert_read_timeout)
    try:
        with opener.open(req, timeout=timeout) as resp:
            status_code = int(getattr(resp, "status", 200))
            if 200 <= status_code < 400:
                return True, f"Reachable at {cfg.litert_base_url} (HTTP {status_code})"
            return False, f"Unexpected HTTP {status_code} at {cfg.litert_base_url}"
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return False, f"Unreachable at {cfg.litert_base_url} ({exc})"


def _check_litert(cfg: BuddhiConfig) -> list[CheckResult]:
    results: list[CheckResult] = []
    missing_status: Status = "fail" if cfg.embeddings_enabled else "warn"

    cli_path = shutil.which("litert-lm")
    if cli_path:
        results.append(
            CheckResult(
                group="litert",
                id="litert_cli",
                label="LiteRT-LM CLI",
                status="pass",
                detail=cli_path,
            )
        )
    else:
        results.append(
            CheckResult(
                group="litert",
                id="litert_cli",
                label="LiteRT-LM CLI",
                status=missing_status,
                detail=(
                    "litert-lm not found on PATH"
                    + (
                        " (required because BUDDHI_EMBEDDINGS=1)"
                        if cfg.embeddings_enabled
                        else " (recommended for hybrid semantic search)"
                    )
                ),
                fix=(
                    "Install LiteRT-LM CLI (recommended for better retrieval), "
                    "then run: litert-lm serve"
                ),
            )
        )

    ok, detail = _probe_litert_endpoint(cfg)
    if ok:
        results.append(
            CheckResult(
                group="litert",
                id="litert_endpoint",
                label="LiteRT-LM endpoint",
                status="pass",
                detail=detail,
            )
        )
    else:
        results.append(
            CheckResult(
                group="litert",
                id="litert_endpoint",
                label="LiteRT-LM endpoint",
                status=missing_status,
                detail=detail,
                fix=(
                    f"Start `litert-lm serve` on {cfg.litert_base_url} and set "
                    "BUDDHI_EMBEDDINGS=1 (recommended), then run: "
                    "buddhi capabilities reindex --embeddings"
                ),
            )
        )

    return results


def run_doctor(repo_root: Path, cfg: BuddhiConfig) -> list[CheckResult]:
    """Run all read-only diagnostic checks for the given repo and config."""
    return [
        *_check_global(repo_root, cfg),
        *_check_project(repo_root),
        *_check_litert(cfg),
    ]


def _summarize(checks: list[CheckResult]) -> dict[str, int]:
    return {
        "pass": sum(1 for c in checks if c.status == "pass"),
        "warn": sum(1 for c in checks if c.status == "warn"),
        "fail": sum(1 for c in checks if c.status == "fail"),
    }


def _supports_unicode(console: Console) -> bool:
    enc = (console.encoding or "").lower()
    return "utf" in enc


def _status_badge(status: Status, use_unicode: bool) -> Text:
    if status == "pass":
        label = "✓ PASS" if use_unicode else "[OK]"
        return Text(label, style="bold green")
    if status == "warn":
        label = "! WARN" if use_unicode else "[WARN]"
        return Text(label, style="bold yellow")
    label = "✗ FAIL" if use_unicode else "[FAIL]"
    return Text(label, style="bold red")


def _render_rich(repo_root: Path, cfg: BuddhiConfig, checks: list[CheckResult]) -> None:
    console = Console()
    use_unicode = _supports_unicode(console)
    summary = _summarize(checks)

    render_banner(console)

    emb_label = (
        f"[green]enabled[/green] ({cfg.litert_model})"
        if cfg.embeddings_enabled
        else "[yellow]disabled[/yellow] (recommended: enable LiteRT-LM)"
    )
    header = (
        f"[bold]Repository:[/bold] {repo_root}\n"
        f"[bold]Global DB:[/bold]  {cfg.capabilities_db}\n"
        f"[bold]Embeddings:[/bold] {emb_label}"
    )
    console.print(
        Panel(
            header,
            title="[bold cyan]BuddhiAI v2.0.0 Doctor[/bold cyan]",
            border_style="cyan",
            padding=(0, 1),
        )
    )

    for group_key in ("global", "project", "litert"):
        group_checks = [c for c in checks if c.group == group_key]
        if not group_checks:
            continue
        table = Table(
            title=_GROUP_TITLES[group_key],
            title_justify="left",
            title_style="bold white",
            box=box.SIMPLE_HEAVY if use_unicode else box.ASCII,
            show_header=True,
            header_style="dim",
            expand=True,
        )
        table.add_column("Status", width=8, no_wrap=True)
        table.add_column("Check", width=22, style="bold")
        table.add_column("Details")
        for c in group_checks:
            table.add_row(_status_badge(c.status, use_unicode), c.label, c.detail)
        console.print(table)

    actionable = [c for c in checks if c.status != "pass" and c.fix]
    if actionable:
        lines = []
        for c in actionable:
            color = "red" if c.status == "fail" else "yellow"
            lines.append(f"[{color}]{c.label}:[/{color}] {c.fix}")
        border = "red" if summary["fail"] > 0 else "yellow"
        console.print(
            Panel(
                "\n".join(lines),
                title="[bold]Recommended Fixes[/bold]",
                border_style=border,
                padding=(0, 1),
            )
        )

    sep = " · " if use_unicode else " | "
    if summary["fail"] > 0:
        footer_style = "bold red"
    elif summary["warn"] > 0:
        footer_style = "bold yellow"
    else:
        footer_style = "bold green"

    console.print(
        f"[{footer_style}]"
        f"{summary['pass']} passed{sep}{summary['warn']} warning(s){sep}{summary['fail']} failed"
        f"[/{footer_style}]"
    )


def doctor_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),
    global_db: Path | None = typer.Option(
        None, "--global-db", help="Override global capabilities.db path."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON diagnostics report."),
) -> None:
    """Check global capability graph, per-project setup, and optional LiteRT-LM CLI."""
    repo_root = resolve_repo_root(repo)
    cfg = load_config(global_db=global_db)
    checks = run_doctor(repo_root, cfg)
    summary = _summarize(checks)
    ok = summary["fail"] == 0

    if as_json:
        payload = {
            "ok": ok,
            "repo_root": str(repo_root),
            "capabilities_db": str(cfg.capabilities_db),
            "embeddings_enabled": cfg.embeddings_enabled,
            "summary": summary,
            "checks": [asdict(c) for c in checks],
        }
        typer.echo(json.dumps(payload, indent=2))
    else:
        _render_rich(repo_root, cfg, checks)

    if not ok:
        raise typer.Exit(1)
