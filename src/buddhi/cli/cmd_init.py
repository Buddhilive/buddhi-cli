"""Typer CLI command: `buddhi init` (global seeding, safe migration, minimal bootstrap)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from buddhi.capabilities.catalog import BOOTSTRAP_DIR, seed_global_catalog
from buddhi.capabilities.migrate import migrate_legacy_agents
from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.ui import print_init_summary, render_banner
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.config import load_config

console = Console()


def _append_unique_lines(file_path: Path, lines: list[str]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    existing = (
        file_path.read_text(encoding="utf-8").splitlines() if file_path.is_file() else []
    )
    existing_set = {line.strip() for line in existing}
    additions = [line for line in lines if line.strip() not in existing_set]
    if not additions:
        return
    combined = [*existing, *additions]
    file_path.write_text("\n".join(combined).rstrip() + "\n", encoding="utf-8")


def _merge_mcp_config(agents_dir: Path, repo_root: Path, global_db: Path) -> None:
    """Idempotently merge the `buddhi` StdIO entry into `.agents/mcp_config.json`."""
    cfg_path = agents_dir / "mcp_config.json"
    data: dict[str, Any] = {}
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                raise ValueError("mcp_config.json must be a JSON object")
            data = loaded
        except (OSError, ValueError):
            bak = cfg_path.with_suffix(".json.bak")
            shutil.copy2(cfg_path, bak)
            return

    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        return
    servers["buddhi"] = {
        "command": sys.executable,
        "args": [
            "-m",
            "buddhi.mcp.server",
            "--root",
            str(repo_root),
            "--capabilities-db",
            str(global_db),
        ],
    }
    tmp = cfg_path.with_suffix(f".json.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, cfg_path)


def _quote_cmd_arg(value: str) -> str:
    """Quote a command path when it contains whitespace."""
    if any(ch.isspace() for ch in value):
        return f'"{value}"'
    return value


def _harden_hooks_config(agents_dir: Path) -> None:
    """Rewrite relative `python hooks/<script>.py` commands to absolute interpreter & paths."""
    hooks_path = agents_dir / "hooks.json"
    if not hooks_path.is_file():
        return
    try:
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
    except (OSError, ValueError):
        return

    hooks_root = data.get("hooks")
    if not isinstance(hooks_root, dict):
        return

    py_exe = _quote_cmd_arg(sys.executable)
    changed = False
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
                parts = cmd.strip().split()
                if len(parts) == 2 and parts[0] in {"python", "python3"}:
                    rel_script = parts[1].replace("\\", "/")
                    if rel_script.startswith("hooks/") and rel_script.endswith(".py"):
                        abs_script = (agents_dir / rel_script).resolve()
                        new_cmd = f"{py_exe} {_quote_cmd_arg(str(abs_script))}"
                        if new_cmd != cmd:
                            hook["command"] = new_cmd
                            changed = True

    if changed:
        tmp = hooks_path.with_suffix(f".json.tmp-{os.getpid()}")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, hooks_path)


def _sync_bootstrap_assets(agents_dir: Path) -> None:
    """Copy minimal bootstrap assets (master rule, hooks) without clobbering memory."""
    if not BOOTSTRAP_DIR.is_dir():
        return
    for src in BOOTSTRAP_DIR.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(BOOTSTRAP_DIR)
        dest = agents_dir / rel
        if rel.parts and rel.parts[0].casefold() == "memory" and dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)


def _resolve_git_info_exclude(repo_root: Path) -> Path | None:
    git_entry = repo_root / ".git"
    if git_entry.is_dir():
        return git_entry / "info" / "exclude"
    if git_entry.is_file():
        raw = git_entry.read_text(encoding="utf-8").strip()
        if raw.startswith("gitdir:"):
            git_dir = (repo_root / raw.split(":", 1)[1].strip()).resolve()
            return git_dir / "info" / "exclude"
    return None


def init_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),
    global_db: Path | None = typer.Option(
        None, "--global-db", help="Override global capabilities.db path."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview migration without writing or deleting any files."
    ),
    no_graph: bool = typer.Option(False, "--no-graph", help="Skip per-repo code graph build."),
    exclude: bool = typer.Option(False, "--exclude", help="Add .buddhi/ to .git/info/exclude."),
    exclude_all: bool = typer.Option(
        False, "--exclude-all", help="Add .buddhi/ and .agents/ to .git/info/exclude."
    ),
    enable_embeddings: bool = typer.Option(
        False, "--enable-embeddings", help="Print LiteRT-LM embedding configuration note."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Initialize global capability graph, migrate legacy `.agents/`, and install master rule."""
    repo_root = (repo or Path.cwd()).resolve()
    cfg = load_config(global_db=global_db)

    if dry_run:
        read_store = (
            CapabilityStore(cfg.capabilities_db, read_only=True)
            if cfg.capabilities_db.is_file()
            else None
        )
        report = migrate_legacy_agents(repo_root, read_store, dry_run=True)
        payload = report.to_dict()
        typer.echo(json.dumps(payload, indent=2))
        return

    store = CapabilityStore(cfg.capabilities_db)
    seed_stats = seed_global_catalog(store)

    # Migrate legacy files BEFORE writing fresh minimal bootstrap
    report = migrate_legacy_agents(repo_root, store, dry_run=False)

    agents_dir = repo_root / ".agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    _sync_bootstrap_assets(agents_dir)
    _harden_hooks_config(agents_dir)

    _merge_mcp_config(agents_dir, repo_root, cfg.capabilities_db)
    _append_unique_lines(agents_dir / ".gitignore", ["memory.local/", "agent-memory-local/"])
    _append_unique_lines(repo_root / ".buddhi" / ".gitignore", ["graphs/"])

    if exclude or exclude_all:
        excl = _resolve_git_info_exclude(repo_root)
        if excl is not None:
            entries = [".buddhi/", ".agents/"] if exclude_all else [".buddhi/"]
            _append_unique_lines(excl, entries)

    graph_summary: dict[str, Any] | None = None
    if not no_graph:
        graph_summary = build_code_graph(repo_root)

    out: dict[str, Any] = {
        "global_db": str(cfg.capabilities_db),
        "seed": seed_stats,
        "migration": report.to_dict(),
        "code_graph": graph_summary,
    }
    if enable_embeddings:
        out["embeddings_note"] = (
            "Set BUDDHI_EMBEDDINGS=1 and run `litert-lm serve` locally on BUDDHI_LITERT_URL "
            "(default http://127.0.0.1:8080)."
        )

    if as_json:
        typer.echo(json.dumps(out, indent=2))
        return

    render_banner(console)
    print_init_summary(
        root=repo_root,
        global_db=cfg.capabilities_db,
        seed_stats=seed_stats,
        migration_imported=len(report.imported),
        migration_removed=len(report.removed),
        migration_preserved=len(report.preserved),
        migration_malformed=len(report.skipped_malformed),
        migration_warnings=report.warnings,
        graph_summary=graph_summary,
        embeddings_note=out.get("embeddings_note"),
        console=console,
    )
