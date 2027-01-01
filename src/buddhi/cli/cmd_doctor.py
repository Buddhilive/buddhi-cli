"""Typer CLI command: `buddhi doctor` (read-only v3.0 health checks)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from buddhi.cli.cmd_init import POST_COMMIT_BEGIN, _resolve_git_dir
from buddhi.core.paths import code_graph_db_path, resolve_repo_root

Status = Literal["pass", "warn", "fail"]


@dataclass(slots=True)
class CheckResult:
    id: str
    label: str
    status: Status
    detail: str
    fix: str | None = None


def _check_code_graph(repo_root: Path) -> CheckResult:
    graph_db = code_graph_db_path(repo_root)
    sync_fix = "Run: buddhi sync"
    if not graph_db.is_file():
        return CheckResult(
            id="code_graph",
            label="Code graph DB",
            status="fail",
            detail=f"Not found at {graph_db}",
            fix=sync_fix,
        )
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
                return CheckResult(
                    id="code_graph",
                    label="Code graph DB",
                    status="fail",
                    detail="Missing required nodes/edges tables",
                    fix=sync_fix,
                )
            nodes = int(conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0])
            edges = int(conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0])
            stale_note = ""
            if "files" in tables:
                stale_count = 0
                for fpath, stored_mtime in conn.execute(
                    "SELECT path, mtime FROM files;"
                ).fetchall():
                    candidate = repo_root / str(fpath)
                    if not candidate.is_file():
                        stale_count += 1
                    elif abs(candidate.stat().st_mtime - float(stored_mtime)) > 1.0:
                        stale_count += 1
                if stale_count:
                    return CheckResult(
                        id="code_graph",
                        label="Code graph DB",
                        status="warn",
                        detail=f"{nodes} nodes, {edges} edges ({stale_count} stale file(s))",
                        fix=sync_fix,
                    )
            return CheckResult(
                id="code_graph",
                label="Code graph DB",
                status="pass" if nodes > 0 else "warn",
                detail=f"{nodes} nodes, {edges} edges{stale_note}",
                fix=None if nodes > 0 else sync_fix,
            )
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        return CheckResult(
            id="code_graph",
            label="Code graph DB",
            status="fail",
            detail=f"Database error: {exc}",
            fix=sync_fix,
        )


def _check_post_commit_hook(repo_root: Path) -> CheckResult:
    git_dir = _resolve_git_dir(repo_root)
    if git_dir is None:
        return CheckResult(
            id="git_post_commit_hook",
            label="Git post-commit hook",
            status="warn",
            detail="No .git directory found",
            fix="Initialize git or run `buddhi sync` manually.",
        )
    hook_path = git_dir / "hooks" / "post-commit"
    if not hook_path.is_file():
        return CheckResult(
            id="git_post_commit_hook",
            label="Git post-commit hook",
            status="warn",
            detail="post-commit hook not installed",
            fix="Run: buddhi init",
        )
    content = hook_path.read_text(encoding="utf-8", errors="ignore")
    if POST_COMMIT_BEGIN in content or "buddhi sync" in content:
        return CheckResult(
            id="git_post_commit_hook",
            label="Git post-commit hook",
            status="pass",
            detail="Installed (runs detached `buddhi sync --quiet`)",
        )
    return CheckResult(
        id="git_post_commit_hook",
        label="Git post-commit hook",
        status="warn",
        detail="post-commit exists without buddhi sync block",
        fix="Run: buddhi init",
    )


def _check_a11y_skill(repo_root: Path) -> CheckResult:
    skill_md = repo_root / ".agents" / "skills" / "a11y" / "SKILL.md"
    if skill_md.is_file():
        return CheckResult(
            id="a11y_skill",
            label="A11Y skill (.agents/skills/a11y/)",
            status="pass",
            detail=str(skill_md.relative_to(repo_root)),
        )
    return CheckResult(
        id="a11y_skill",
        label="A11Y skill (.agents/skills/a11y/)",
        status="fail",
        detail="Missing .agents/skills/a11y/SKILL.md",
        fix="Run: buddhi init",
    )


def _check_mcp_config(repo_root: Path) -> CheckResult:
    mcp_json = repo_root / ".agents" / "mcp_config.json"
    if not mcp_json.is_file():
        return CheckResult(
            id="mcp_config",
            label="MCP config",
            status="fail",
            detail="Missing .agents/mcp_config.json",
            fix="Run: buddhi init",
        )
    try:
        data = json.loads(mcp_json.read_text(encoding="utf-8"))
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if isinstance(servers, dict) and "buddhi" in servers:
            return CheckResult(
                id="mcp_config",
                label="MCP config",
                status="pass",
                detail="buddhi server configured in .agents/mcp_config.json",
            )
        return CheckResult(
            id="mcp_config",
            label="MCP config",
            status="fail",
            detail="Missing 'buddhi' entry in .agents/mcp_config.json",
            fix="Run: buddhi init",
        )
    except (OSError, ValueError) as exc:
        return CheckResult(
            id="mcp_config",
            label="MCP config",
            status="fail",
            detail=f"Invalid mcp_config.json: {exc}",
            fix="Run: buddhi init",
        )


def _check_trm_model() -> CheckResult:
    import importlib.resources as importlib_resources

    from buddhi.codegraph.scoring.trm import resolve_bundled_model_traversable

    try:
        trav = resolve_bundled_model_traversable()
        model_bytes = trav.read_bytes()
    except Exception as exc:
        return CheckResult(
            id="trm_model",
            label="TRM ONNX model (buddhi-trm.onnx)",
            status="fail",
            detail=f"Bundled model missing or unreadable: {exc}",
            fix="Reinstall buddhi-ai or restore src/buddhi/assets/models/buddhi-trm.onnx",
        )

    size_kb = len(model_bytes) / 1024.0
    try:
        import onnxruntime as ort  # type: ignore[import-not-found]
    except ImportError:
        return CheckResult(
            id="trm_model",
            label="TRM ONNX model (buddhi-trm.onnx)",
            status="warn",
            detail=f"Model present ({size_kb:.1f} KB), but onnxruntime is not installed (using DiffusionScorer fallback)",
            fix="Install onnxruntime: pip install 'onnxruntime>=1.18.0'",
        )

    try:
        with importlib_resources.as_file(trav) as resolved_path:
            session = ort.InferenceSession(
                str(resolved_path), providers=["CPUExecutionProvider"]
            )
        ins = ", ".join(i.name for i in session.get_inputs())
        outs = ", ".join(o.name for o in session.get_outputs())
        return CheckResult(
            id="trm_model",
            label="TRM ONNX model (buddhi-trm.onnx)",
            status="pass",
            detail=f"Loaded OK ({size_kb:.1f} KB | inputs: {ins} -> outputs: {outs})",
        )
    except Exception as exc:
        return CheckResult(
            id="trm_model",
            label="TRM ONNX model (buddhi-trm.onnx)",
            status="fail",
            detail=f"Failed to load in onnxruntime: {exc}",
            fix="Verify buddhi-trm.onnx integrity and onnxruntime version.",
        )


def run_doctor(repo_root: Path) -> list[CheckResult]:
    """Run all read-only v3.0 diagnostic checks for the given repository."""
    return [
        _check_code_graph(repo_root),
        _check_post_commit_hook(repo_root),
        _check_a11y_skill(repo_root),
        _check_mcp_config(repo_root),
        _check_trm_model(),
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
        f"[bold]BuddhiAI Doctor (v3.0)[/bold]\n"
        f"[bold]Repo Root:[/bold]  {repo_root}\n"
        f"[bold]Summary:[/bold]    [green]{summary['pass']} pass[/green]  "
        f"[yellow]{summary['warn']} warn[/yellow]  [red]{summary['fail']} fail[/red]"
    )
    console.print(Panel(header, border_style="cyan", expand=False))

    tbl = Table(show_header=True, header_style="bold")
    tbl.add_column("Status", width=8)
    tbl.add_column("Check", style="bold")
    tbl.add_column("Detail")
    for c in checks:
        detail_text = c.detail
        if c.fix and c.status != "pass":
            detail_text = f"{c.detail}\n[dim]Fix: {c.fix}[/dim]"
        tbl.add_row(_status_badge(c.status, use_unicode), c.label, detail_text)
    console.print(tbl)


def doctor_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    as_json: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Validate SQLite graph health, git post-commit hook, a11y skill, and MCP config."""
    repo_root = repo.expanduser().resolve() if repo is not None else resolve_repo_root()
    checks = run_doctor(repo_root)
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
