"""Typer CLI command: `buddhi doctor` (read-only harness & TokenWise health checks)."""

from __future__ import annotations

import json
import shutil
import sqlite3
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from buddhi.core.config import RESERVED_NATIVE_COMMANDS, BuddhiConfig, load_config
from buddhi.core.paths import code_graph_db_path, resolve_repo_root
from buddhi.core.security import ValidationError, validate_loopback_http_url
from buddhi.metrics import MetricsStore, is_duckdb_available
from buddhi.tokenwise.store import tokenwise_db_path

Status = Literal["pass", "warn", "fail"]
Group = Literal["project", "tokenwise", "litert"]


@dataclass(slots=True)
class CheckResult:
    group: Group
    id: str
    label: str
    status: Status
    detail: str
    fix: str | None = None


def _iter_hook_handlers(hooks_data: dict) -> list[dict]:
    """Yield hook handler dicts from either named-hook or top-level 'hooks' schema."""
    handlers: list[dict] = []
    if isinstance(hooks_data.get("hooks"), dict):
        groups = [hooks_data["hooks"]]
    else:
        groups = [v for v in hooks_data.values() if isinstance(v, dict)]

    for group in groups:
        for entries in group.values():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                nested = entry.get("hooks")
                if isinstance(nested, list):
                    for hook in nested:
                        if isinstance(hook, dict):
                            handlers.append(hook)
                elif isinstance(entry.get("command"), str):
                    handlers.append(entry)
    return handlers


def _extract_hook_scripts(hooks_data: dict) -> list[str]:
    """Extract Python script paths referenced inside a parsed hooks.json object."""
    import shlex

    scripts: list[str] = []
    for hook in _iter_hook_handlers(hooks_data):
        cmd = hook.get("command")
        if not isinstance(cmd, str):
            continue
        try:
            parts = shlex.split(cmd, posix=False)
        except ValueError:
            parts = cmd.strip().split()
        for part in parts:
            cleaned = part.strip('"').strip("'")
            if cleaned.lower().endswith(".py"):
                scripts.append(cleaned)
    return scripts


def _check_project(repo_root: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    agents_dir = repo_root / ".agents"
    init_fix = "Run: buddhi init"

    # 1. Master rule
    rule_path = agents_dir / "rules" / "buddhi.md"
    if rule_path.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_rule",
                label="Master rule (buddhi.md)",
                status="pass",
                detail=str(rule_path.relative_to(repo_root)),
            )
        )
    else:
        results.append(
            CheckResult(
                group="project",
                id="project_rule",
                label="Master rule (buddhi.md)",
                status="fail",
                detail="Missing .agents/rules/buddhi.md",
                fix=init_fix,
            )
        )

    # 2. Stale legacy rule check
    stale_rule = agents_dir / "rules" / "buddhi-mcp.md"
    if stale_rule.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_stale_rule",
                label="Stale rule check",
                status="warn",
                detail="Legacy .agents/rules/buddhi-mcp.md is still present",
                fix=init_fix,
            )
        )

    # 3. Skills directory & reserved native command check
    skills_dir = agents_dir / "skills"
    if skills_dir.is_dir():
        skill_dirs = sorted(p.name for p in skills_dir.iterdir() if p.is_dir())
        shadowed = sorted(set(skill_dirs) & RESERVED_NATIVE_COMMANDS)
        if shadowed:
            results.append(
                CheckResult(
                    group="project",
                    id="project_skills",
                    label="Skills (.agents/skills/)",
                    status="fail",
                    detail=(
                        f"{len(skill_dirs)} skill(s); reserved command(s) shadowed: "
                        + ", ".join(shadowed)
                    ),
                    fix=(
                        f"Remove .agents/skills/{shadowed[0]} (Antigravity owns built-in commands)."
                    ),
                )
            )
        elif skill_dirs:
            results.append(
                CheckResult(
                    group="project",
                    id="project_skills",
                    label="Skills (.agents/skills/)",
                    status="pass",
                    detail=f"{len(skill_dirs)} skill(s) installed",
                )
            )
        else:
            results.append(
                CheckResult(
                    group="project",
                    id="project_skills",
                    label="Skills (.agents/skills/)",
                    status="warn",
                    detail="No skills installed in .agents/skills/",
                    fix=init_fix,
                )
            )
    else:
        results.append(
            CheckResult(
                group="project",
                id="project_skills",
                label="Skills (.agents/skills/)",
                status="fail",
                detail="Missing .agents/skills/",
                fix=init_fix,
            )
        )

    # 4. Specialist agents
    specialists_dir = agents_dir / "agents"
    if specialists_dir.is_dir():
        agent_files = sorted(p.name for p in specialists_dir.glob("*.md"))
        results.append(
            CheckResult(
                group="project",
                id="project_agents",
                label="Specialist agents",
                status="pass" if agent_files else "warn",
                detail=f"{len(agent_files)} agent playbook(s) in .agents/agents/",
                fix=None if agent_files else init_fix,
            )
        )
    else:
        results.append(
            CheckResult(
                group="project",
                id="project_agents",
                label="Specialist agents",
                status="warn",
                detail="Missing .agents/agents/",
                fix=init_fix,
            )
        )

    # 5. Hooks & hooks.json
    hooks_json = agents_dir / "hooks.json"
    hooks_dir = agents_dir / "hooks"
    if hooks_json.is_file() and hooks_dir.is_dir():
        try:
            data = json.loads(hooks_json.read_text(encoding="utf-8"))
            if isinstance(data, dict) and _iter_hook_handlers(data):
                results.append(
                    CheckResult(
                        group="project",
                        id="project_hooks",
                        label="Hooks config",
                        status="pass",
                        detail="hooks.json valid and hooks/ present",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        group="project",
                        id="project_hooks",
                        label="Hooks config",
                        status="fail",
                        detail="hooks.json contains no valid hook definitions",
                        fix=f"{init_fix} --force",
                    )
                )
        except (OSError, ValueError) as exc:
            results.append(
                CheckResult(
                    group="project",
                    id="project_hooks",
                    label="Hooks config",
                    status="fail",
                    detail=f"Invalid hooks.json: {exc}",
                    fix=f"{init_fix} --force",
                )
            )
    else:
        results.append(
            CheckResult(
                group="project",
                id="project_hooks",
                label="Hooks config",
                status="fail",
                detail="Missing .agents/hooks.json or .agents/hooks/",
                fix=init_fix,
            )
        )

    # 6. MCP config
    mcp_json = agents_dir / "mcp_config.json"
    if mcp_json.is_file():
        try:
            data = json.loads(mcp_json.read_text(encoding="utf-8"))
            servers = data.get("mcpServers") if isinstance(data, dict) else None
            if isinstance(servers, dict) and "buddhi" in servers:
                results.append(
                    CheckResult(
                        group="project",
                        id="project_mcp_config",
                        label="MCP config",
                        status="pass",
                        detail="buddhi server configured in .agents/mcp_config.json",
                    )
                )
            else:
                results.append(
                    CheckResult(
                        group="project",
                        id="project_mcp_config",
                        label="MCP config",
                        status="fail",
                        detail="Missing 'buddhi' entry in .agents/mcp_config.json",
                        fix=init_fix,
                    )
                )
        except (OSError, ValueError) as exc:
            results.append(
                CheckResult(
                    group="project",
                    id="project_mcp_config",
                    label="MCP config",
                    status="fail",
                    detail=f"Invalid mcp_config.json: {exc}",
                    fix=init_fix,
                )
            )
    else:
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

    # 7. Code graph DB
    graph_db = code_graph_db_path(repo_root)
    gen_fix = "Run: buddhi generate"
    if not graph_db.is_file():
        results.append(
            CheckResult(
                group="project",
                id="project_code_graph",
                label="Code graph DB",
                status="warn",
                detail=f"Not found at {graph_db}",
                fix=gen_fix,
            )
        )
    else:
        try:
            conn = sqlite3.connect(f"file:{graph_db}?mode=ro", uri=True)
            try:
                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table';"
                    ).fetchall()
                }
                if "nodes" not in tables or "edges" not in tables:
                    results.append(
                        CheckResult(
                            group="project",
                            id="project_code_graph",
                            label="Code graph DB",
                            status="fail",
                            detail="Missing required nodes/edges tables",
                            fix=gen_fix,
                        )
                    )
                else:
                    nodes = int(conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0])
                    edges = int(conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0])
                    results.append(
                        CheckResult(
                            group="project",
                            id="project_code_graph",
                            label="Code graph DB",
                            status="pass" if nodes > 0 else "warn",
                            detail=f"{nodes} nodes, {edges} edges",
                            fix=None if nodes > 0 else gen_fix,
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


def _check_tokenwise_and_metrics(repo_root: Path, cfg: BuddhiConfig) -> list[CheckResult]:
    results: list[CheckResult] = []
    tw_db = tokenwise_db_path(repo_root)
    if tw_db.is_file():
        results.append(
            CheckResult(
                group="tokenwise",
                id="tokenwise_db",
                label="TokenWise store",
                status="pass",
                detail=str(tw_db.relative_to(repo_root)),
            )
        )
    else:
        results.append(
            CheckResult(
                group="tokenwise",
                id="tokenwise_db",
                label="TokenWise store",
                status="warn",
                detail="Not initialized yet (created on first trimmed command)",
            )
        )

    if is_duckdb_available():
        store = MetricsStore(
            cfg.metrics_db,
            spool_path=cfg.metrics_spool,
            retention_days=cfg.metrics_retention_days,
        )
        info = store.status()
        results.append(
            CheckResult(
                group="tokenwise",
                id="metrics_db",
                label="Metrics (DuckDB)",
                status="pass",
                detail=(f"{info.get('events', 0)} events, spool={info.get('spool_pending', 0)}"),
            )
        )
    else:
        results.append(
            CheckResult(
                group="tokenwise",
                id="metrics_db",
                label="Metrics (DuckDB)",
                status="warn",
                detail="DuckDB optional extra not installed (pip install 'buddhi-ai[metrics]')",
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
        def redirect_request(self, req, fp, code, msg, headers, newurl):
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
                status="warn",
                detail="litert-lm not found on PATH (optional for TokenWise Gemma evolution)",
                fix="Install LiteRT-LM CLI to enable local Gemma rule synthesis in TokenWise.",
            )
        )

    ok, detail = _probe_litert_endpoint(cfg)
    results.append(
        CheckResult(
            group="litert",
            id="litert_endpoint",
            label="LiteRT-LM endpoint",
            status="pass" if ok else "warn",
            detail=detail,
            fix=(
                None
                if ok
                else f"Optional: start `litert-lm serve` on {cfg.litert_base_url} for TokenWise."
            ),
        )
    )
    return results


def run_doctor(repo_root: Path, cfg: BuddhiConfig) -> list[CheckResult]:
    """Run all read-only diagnostic checks for the given repo and config."""
    return [
        *_check_project(repo_root),
        *_check_tokenwise_and_metrics(repo_root, cfg),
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
        return Text("✓ PASS" if use_unicode else "[OK]", style="bold green")
    if status == "warn":
        return Text("! WARN" if use_unicode else "[WARN]", style="bold yellow")
    return Text("✗ FAIL" if use_unicode else "[FAIL]", style="bold red")


def _render_rich(repo_root: Path, checks: list[CheckResult]) -> None:
    console = Console()
    use_unicode = _supports_unicode(console)
    summary = _summarize(checks)

    header = Text.from_markup(
        f"[bold]BuddhiAI Doctor[/bold]\n"
        f"[bold]Repo Root:[/bold]  {repo_root}\n"
        f"[bold]Summary:[/bold]    [green]{summary['pass']} pass[/green]  "
        f"[yellow]{summary['warn']} warn[/yellow]  [red]{summary['fail']} fail[/red]"
    )
    console.print(Panel(header, border_style="cyan", expand=False))

    groups: list[tuple[Group, str]] = [
        ("project", "Per-Project .agents/ & Code Graph"),
        ("tokenwise", "TokenWise & Metrics"),
        ("litert", "Optional LiteRT-LM / Gemma (TokenWise)"),
    ]
    for grp_key, grp_title in groups:
        grp_checks = [c for c in checks if c.group == grp_key]
        if not grp_checks:
            continue
        tbl = Table(title=grp_title, title_justify="left", show_header=True, header_style="bold")
        tbl.add_column("Status", width=8)
        tbl.add_column("Check", style="bold")
        tbl.add_column("Detail")
        for c in grp_checks:
            detail_text = c.detail
            if c.fix and c.status != "pass":
                detail_text = f"{c.detail}\n[dim]Fix: {c.fix}[/dim]"
            tbl.add_row(_status_badge(c.status, use_unicode), c.label, detail_text)
        console.print(tbl)


def doctor_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    as_json: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Check per-project `.agents/`, code graph, TokenWise/metrics, and optional LiteRT-LM."""
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    cfg = load_config()
    checks = run_doctor(repo_root, cfg)
    summary = _summarize(checks)

    if as_json:
        payload = {
            "repo_root": str(repo_root),
            "summary": summary,
            "checks": [asdict(c) for c in checks],
        }
        typer.echo(json.dumps(payload, indent=2))
    else:
        _render_rich(repo_root, checks)

    if summary["fail"] > 0:
        raise typer.Exit(code=1)
