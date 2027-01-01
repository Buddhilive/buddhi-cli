"""Typer CLI command: `buddhi init` (safe v3.0 bootstrap & legacy cleanup)."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import shutil
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from buddhi.cli.ui import print_init_summary, render_banner
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.models import InitReport

console = Console()

BOOTSTRAP_DIR: Path = Path(__file__).resolve().parent.parent / "assets" / "bootstrap"
LEGACY_MANIFEST_PATH: Path = (
    Path(__file__).resolve().parent.parent / "assets" / "catalog" / "legacy_manifest.json"
)
POST_COMMIT_BEGIN = "# >>> buddhi-cli post-commit >>>"
POST_COMMIT_END = "# <<< buddhi-cli post-commit <<<"
POST_COMMIT_BLOCK = (
    f"{POST_COMMIT_BEGIN}\n"
    "if command -v buddhi >/dev/null 2>&1; then\n"
    "  nohup buddhi sync --quiet >/dev/null 2>&1 &\n"
    "fi\n"
    f"{POST_COMMIT_END}\n"
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_legacy_manifest() -> tuple[list[str], dict[str, set[str]]]:
    if not LEGACY_MANIFEST_PATH.is_file():
        return [".agents/skills/a11y/**"], {}
    try:
        data = json.loads(LEGACY_MANIFEST_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            whitelist = [str(p) for p in (data.get("whitelist") or [])]
            files = {
                str(k): {str(h) for h in (v or [])}
                for k, v in (data.get("files") or {}).items()
                if isinstance(v, list)
            }
            return whitelist, files
    except (OSError, ValueError):
        pass
    return [".agents/skills/a11y/**"], {}


def _is_whitelisted(rel_posix: str, whitelist: list[str]) -> bool:
    for pattern in whitelist:
        if pattern.endswith("/**") and rel_posix.startswith(pattern[:-2]):
            return True
        if fnmatch.fnmatch(rel_posix, pattern):
            return True
    return False


def _append_unique_lines(file_path: Path, lines: list[str]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    existing = file_path.read_text(encoding="utf-8").splitlines() if file_path.is_file() else []
    existing_set = {line.strip() for line in existing}
    additions = [line for line in lines if line.strip() not in existing_set]
    if not additions:
        return
    combined = [*existing, *additions]
    file_path.write_text("\n".join(combined).rstrip() + "\n", encoding="utf-8")


def _prune_empty_dirs(root: Path, *, remove_root: bool = False) -> None:
    """Recursively remove empty directories under root."""
    if not root.is_dir():
        return
    for d in sorted((p for p in root.rglob("*") if p.is_dir()), reverse=True):
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass
    if remove_root:
        try:
            if not any(root.iterdir()):
                root.rmdir()
        except OSError:
            pass


def _cleanup_legacy(
    repo_root: Path,
    report: InitReport,
    *,
    dry_run: bool,
) -> None:
    """Clean known v1.1.0 (`.agent/`) and v2.0.0 (`.agents/`) legacy files safely."""
    whitelist, manifest_files = _load_legacy_manifest()
    if not manifest_files:
        return

    backup_root: Path | None = None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    for dir_name in (".agent", ".agents"):
        legacy_dir = repo_root / dir_name
        if not legacy_dir.is_dir() or legacy_dir.is_symlink():
            continue
        candidates = sorted(p for p in legacy_dir.rglob("*") if p.is_file() or p.is_symlink())
        for path in candidates:
            rel_posix = path.relative_to(repo_root).as_posix()
            if _is_whitelisted(rel_posix, whitelist):
                continue
            if path.is_symlink():
                report.skipped_symlinks.append(rel_posix)
                continue
            known_hashes = manifest_files.get(rel_posix)
            if not known_hashes:
                # Unknown file: leave untouched
                continue
            digest = _sha256_file(path)
            if digest in known_hashes:
                report.removed.append(rel_posix)
                if not dry_run:
                    path.unlink()
            else:
                report.backed_up.append(rel_posix)
                report.preserved.append(rel_posix)
                report.warnings.append(
                    f"Backed up modified legacy file `{rel_posix}` to "
                    f".buddhi/legacy-backup/{stamp}/{rel_posix}"
                )
                if not dry_run:
                    if backup_root is None:
                        backup_root = repo_root / ".buddhi" / "legacy-backup" / stamp
                    dest = backup_root / rel_posix
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(path), str(dest))

        if not dry_run:
            _prune_empty_dirs(legacy_dir, remove_root=(dir_name == ".agent"))


def _record_asset_write(
    dest: Path,
    rel_posix: str,
    report: InitReport,
    *,
    force: bool,
) -> bool:
    if dest.is_symlink():
        report.skipped_symlinks.append(rel_posix)
        return False
    if dest.exists():
        if not force:
            report.skipped.append(rel_posix)
            return False
        report.updated.append(rel_posix)
        return True
    report.copied.append(rel_posix)
    return True


def _install_v3_assets(
    agents_dir: Path,
    report: InitReport,
    *,
    force: bool,
    dry_run: bool,
) -> None:
    """Install only v3.0 assets: a11y skill, graph rule, graph_context hook, and hooks.json."""
    if not BOOTSTRAP_DIR.is_dir():
        report.warnings.append(f"Bootstrap asset directory missing: {BOOTSTRAP_DIR}")
        return

    # 1. a11y skill
    a11y_src = BOOTSTRAP_DIR / "skills" / "a11y"
    if a11y_src.is_dir():
        for src in sorted(a11y_src.rglob("*")):
            if src.is_dir():
                continue
            rel = src.relative_to(BOOTSTRAP_DIR)
            dest = agents_dir / rel
            if _record_asset_write(dest, rel.as_posix(), report, force=force) and not dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)

    # 2. rules/buddhi.md, hooks/graph_context.py, hooks.json
    for rel_str in ("rules/buddhi.md", "hooks/graph_context.py", "hooks.json"):
        src = BOOTSTRAP_DIR / rel_str
        if not src.is_file():
            continue
        dest = agents_dir / rel_str
        if _record_asset_write(dest, rel_str, report, force=force) and not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)


def _merge_mcp_config(agents_dir: Path, repo_root: Path) -> None:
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
        ],
    }
    tmp = cfg_path.with_suffix(f".json.tmp-{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, cfg_path)


def _quote_cmd_arg(value: str) -> str:
    if any(ch.isspace() for ch in value):
        return f'"{value}"'
    return value


def _harden_handler_command(handler: dict[str, Any], agents_dir: Path, py_exe: str) -> bool:
    cmd = handler.get("command")
    if not isinstance(cmd, str):
        return False
    parts = cmd.strip().split()
    if len(parts) == 2 and parts[0] in {"python", "python3"}:
        rel_script = parts[1].replace("\\", "/")
        if rel_script.startswith("hooks/") and rel_script.endswith(".py"):
            abs_script = (agents_dir / rel_script).resolve()
            new_cmd = f"{py_exe} {_quote_cmd_arg(str(abs_script))}"
            if new_cmd != cmd:
                handler["command"] = new_cmd
                return True
    return False


def _harden_hooks_config(agents_dir: Path) -> None:
    hooks_path = agents_dir / "hooks.json"
    if not hooks_path.is_file():
        return
    try:
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return
    except (OSError, ValueError):
        return

    py_exe = _quote_cmd_arg(sys.executable)
    changed = False
    for spec in data.values():
        if not isinstance(spec, dict):
            continue
        for entries in spec.values():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                nested = entry.get("hooks")
                if isinstance(nested, list):
                    for hook in nested:
                        if isinstance(hook, dict) and _harden_handler_command(
                            hook, agents_dir, py_exe
                        ):
                            changed = True
                elif _harden_handler_command(entry, agents_dir, py_exe):
                    changed = True

    if changed:
        tmp = hooks_path.with_suffix(f".json.tmp-{os.getpid()}")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, hooks_path)


def _resolve_git_dir(repo_root: Path) -> Path | None:
    git_entry = repo_root / ".git"
    if git_entry.is_dir():
        return git_entry
    if git_entry.is_file():
        raw = git_entry.read_text(encoding="utf-8").strip()
        if raw.startswith("gitdir:"):
            return (repo_root / raw.split(":", 1)[1].strip()).resolve()
    return None


def _install_git_post_commit_hook(repo_root: Path, report: InitReport) -> None:
    """Install or append a detached `buddhi sync --quiet` git post-commit hook."""
    git_dir = _resolve_git_dir(repo_root)
    if git_dir is None:
        return
    hooks_dir = git_dir / "hooks"
    hook_path = hooks_dir / "post-commit"
    try:
        hooks_dir.mkdir(parents=True, exist_ok=True)
        if hook_path.is_file():
            existing = hook_path.read_text(encoding="utf-8")
            if POST_COMMIT_BEGIN in existing:
                return
            sep = "" if existing.endswith("\n") else "\n"
            hook_path.write_text(existing + sep + "\n" + POST_COMMIT_BLOCK, encoding="utf-8")
        else:
            hook_path.write_text("#!/bin/sh\n\n" + POST_COMMIT_BLOCK, encoding="utf-8")
        mode = hook_path.stat().st_mode
        hook_path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError as exc:
        report.warnings.append(f"Could not install git post-commit hook: {exc}")


def init_command(
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    force: bool = typer.Option(
        False, "--force", help="Overwrite existing managed rule, skill, and hook files."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview changes without writing or deleting any files."
    ),
    clean_legacy: bool = typer.Option(
        True,
        "--clean-legacy/--no-clean-legacy",
        help="Remove known unmodified v1.1.0/v2.0.0 legacy files and back up modified ones.",
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip interactive confirmation prompts."
    ),
    no_graph: bool = typer.Option(False, "--no-graph", help="Skip per-repo code graph build."),
    exclude: bool = typer.Option(False, "--exclude", help="Add .buddhi/ to .git/info/exclude."),
    exclude_all: bool = typer.Option(
        False, "--exclude-all", help="Add .buddhi/ and .agents/ to .git/info/exclude."
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Bootstrap `.agents/` (a11y skill, graph rule, hook, MCP) and clean legacy v1/v2 files."""
    _ = yes  # Reserved for non-interactive safety parity across CI/scripts
    repo_root = (repo or Path.cwd()).resolve()
    agents_dir = repo_root / ".agents"
    report = InitReport(dry_run=dry_run, repo_root=str(repo_root))

    if dry_run:
        if clean_legacy:
            _cleanup_legacy(repo_root, report, dry_run=True)
        _install_v3_assets(agents_dir, report, force=force, dry_run=True)
        typer.echo(json.dumps(report.to_dict(), indent=2))
        return

    agents_dir.mkdir(parents=True, exist_ok=True)
    if clean_legacy:
        _cleanup_legacy(repo_root, report, dry_run=False)
    _install_v3_assets(agents_dir, report, force=force, dry_run=False)
    _harden_hooks_config(agents_dir)
    _merge_mcp_config(agents_dir, repo_root)
    _install_git_post_commit_hook(repo_root, report)
    _append_unique_lines(repo_root / ".buddhi" / ".gitignore", ["graphs/"])

    if exclude or exclude_all:
        git_dir = _resolve_git_dir(repo_root)
        if git_dir is not None:
            entries = [".buddhi/", ".agents/"] if exclude_all else [".buddhi/"]
            _append_unique_lines(git_dir / "info" / "exclude", entries)
        else:
            report.warnings.append("Skipped --exclude: no .git directory or gitdir file found.")

    graph_summary: dict[str, Any] | None = None
    if not no_graph:
        graph_summary = build_code_graph(repo_root)

    out: dict[str, Any] = {
        "init": report.to_dict(),
        "code_graph": graph_summary,
    }
    if as_json:
        typer.echo(json.dumps(out, indent=2))
        return

    skills_count = (
        sum(1 for p in (agents_dir / "skills").iterdir() if p.is_dir())
        if (agents_dir / "skills").is_dir()
        else 0
    )
    render_banner(console)
    print_init_summary(
        root=repo_root,
        copied=len(report.copied),
        updated=len(report.updated),
        skipped=len(report.skipped),
        removed=len(report.removed),
        preserved=len(report.preserved),
        skills_count=skills_count,
        agents_count=0,
        warnings=report.warnings,
        graph_summary=graph_summary,
        minimal=False,
        console=console,
    )
