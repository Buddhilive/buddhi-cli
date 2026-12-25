"""Typer CLI command: `buddhi init` (non-destructive per-project `.agents/` bootstrap)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from buddhi.cli.ui import print_init_summary, render_banner
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.config import (
    LEGACY_SDD_SKILLS,
    LEGACY_SDD_TEMPLATES,
    MINIMAL_AGENTS,
    MINIMAL_HOOKS,
    MINIMAL_SKILLS,
    STALE_RULES,
)
from buddhi.core.models import InitReport

console = Console()

BOOTSTRAP_DIR: Path = Path(__file__).resolve().parent.parent / "assets" / "bootstrap"
MINIMAL_RULE_PATH: Path = (
    Path(__file__).resolve().parent.parent / "assets" / "catalog" / "buddhi-minimal.md"
)
LEGACY_HASHES_PATH: Path = (
    Path(__file__).resolve().parent.parent / "assets" / "catalog" / "legacy_sdd_hashes.json"
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_legacy_hashes() -> dict[str, dict[str, list[str]]]:
    if not LEGACY_HASHES_PATH.is_file():
        return {"skills": {}, "templates": {}}
    try:
        data = json.loads(LEGACY_HASHES_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "skills": dict(data.get("skills") or {}),
                "templates": dict(data.get("templates") or {}),
            }
    except (OSError, ValueError):
        pass
    return {"skills": {}, "templates": {}}


def _append_unique_lines(file_path: Path, lines: list[str]) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    existing = file_path.read_text(encoding="utf-8").splitlines() if file_path.is_file() else []
    existing_set = {line.strip() for line in existing}
    additions = [line for line in lines if line.strip() not in existing_set]
    if not additions:
        return
    combined = [*existing, *additions]
    file_path.write_text("\n".join(combined).rstrip() + "\n", encoding="utf-8")


def _cleanup_legacy_and_stale(agents_dir: Path, report: InitReport, *, dry_run: bool) -> None:
    """Remove stale capability-graph rule and unmodified legacy SDD skills/templates."""
    hashes = _load_legacy_hashes()

    # 1. Remove stale capability-graph rule(s)
    rules_dir = agents_dir / "rules"
    if rules_dir.is_dir():
        for name in sorted(STALE_RULES):
            target = rules_dir / name
            if target.is_symlink():
                report.skipped_symlinks.append(str(target.relative_to(agents_dir)))
                continue
            if target.is_file():
                rel = target.relative_to(agents_dir).as_posix()
                report.removed.append(rel)
                if not dry_run:
                    target.unlink()

    # 2. Purge legacy SDD skills only if SKILL.md hash matches bundled copy
    skills_dir = agents_dir / "skills"
    skill_hashes = hashes.get("skills", {})
    if skills_dir.is_dir():
        for skill_name in sorted(LEGACY_SDD_SKILLS):
            skill_dir = skills_dir / skill_name
            if not skill_dir.exists() and not skill_dir.is_symlink():
                continue
            if skill_dir.is_symlink():
                report.skipped_symlinks.append(f"skills/{skill_name}")
                continue
            # Keep skills intentionally restored in current bootstrap (e.g. verify, review)
            if (BOOTSTRAP_DIR / "skills" / skill_name).is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file() or skill_md.is_symlink():
                continue
            digest = _sha256_file(skill_md)
            known = set(skill_hashes.get(skill_name, []))
            rel = f"skills/{skill_name}"
            if digest in known:
                report.removed.append(rel)
                if not dry_run:
                    shutil.rmtree(skill_dir)
            else:
                report.preserved.append(rel)
                report.warnings.append(
                    f"Preserved modified legacy SDD skill `{rel}` (hash mismatch)."
                )

    # 3. Purge legacy SDD templates only if hash matches bundled copy
    templates_dir = agents_dir / "templates"
    tpl_hashes = hashes.get("templates", {})
    if templates_dir.is_dir():
        for tpl_name in sorted(LEGACY_SDD_TEMPLATES):
            tpl_file = templates_dir / tpl_name
            if not tpl_file.exists() and not tpl_file.is_symlink():
                continue
            if tpl_file.is_symlink():
                report.skipped_symlinks.append(f"templates/{tpl_name}")
                continue
            digest = _sha256_file(tpl_file)
            known = set(tpl_hashes.get(tpl_name, []))
            rel = f"templates/{tpl_name}"
            if digest in known:
                report.removed.append(rel)
                if not dry_run:
                    tpl_file.unlink()
            else:
                report.preserved.append(rel)
                report.warnings.append(
                    f"Preserved modified legacy SDD template `{rel}` (hash mismatch)."
                )
        if not dry_run:
            try:
                if templates_dir.is_dir() and not any(templates_dir.iterdir()):
                    templates_dir.rmdir()
            except OSError:
                pass


def _should_copy_minimal(rel: Path) -> bool:
    """Return True if a bootstrap asset relative path belongs to the `--minimal` profile."""
    if not rel.parts:
        return False
    top = rel.parts[0]
    if top == "skills":
        return len(rel.parts) >= 2 and rel.parts[1] in MINIMAL_SKILLS
    if top == "agents":
        return len(rel.parts) == 2 and rel.parts[1] in MINIMAL_AGENTS
    if top == "hooks":
        return len(rel.parts) == 2 and rel.parts[1] in MINIMAL_HOOKS
    if top.casefold() == "memory":
        return True
    # rules/buddhi.md and hooks.json are generated separately for minimal mode
    return False


def _handler_script_name(handler: dict[str, Any]) -> str | None:
    cmd = handler.get("command")
    if not isinstance(cmd, str):
        return None
    parts = cmd.strip().split()
    if len(parts) == 2 and parts[0] in {"python", "python3"}:
        return parts[1].replace("\\", "/").rsplit("/", 1)[-1]
    return None


def _filter_hooks_config(
    hooks_data: dict[str, Any], allowed_scripts: frozenset[str]
) -> dict[str, Any]:
    """Filter an Antigravity named-hook hooks.json mapping to allowed_scripts."""
    filtered: dict[str, dict[str, Any]] = {}
    for hook_name, spec in hooks_data.items():
        if not isinstance(spec, dict):
            continue
        new_spec: dict[str, Any] = {}
        for event_name, entries in spec.items():
            if not isinstance(entries, list):
                if event_name == "enabled":
                    new_spec[event_name] = entries
                continue
            kept_entries: list[dict[str, Any]] = []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                nested = entry.get("hooks")
                if isinstance(nested, list):
                    kept_hooks = [
                        dict(h)
                        for h in nested
                        if isinstance(h, dict) and _handler_script_name(h) in allowed_scripts
                    ]
                    if kept_hooks:
                        new_entry = dict(entry)
                        new_entry["hooks"] = kept_hooks
                        kept_entries.append(new_entry)
                elif _handler_script_name(entry) in allowed_scripts:
                    kept_entries.append(dict(entry))
            if kept_entries:
                new_spec[event_name] = kept_entries
        if new_spec:
            filtered[hook_name] = new_spec
    return filtered


def _record_asset_write(
    dest: Path,
    rel_posix: str,
    report: InitReport,
    *,
    force: bool,
    is_memory: bool = False,
) -> bool:
    """Record asset status in InitReport and return True when the file should be written."""
    if dest.is_symlink():
        report.skipped_symlinks.append(rel_posix)
        return False
    if dest.exists():
        # Never overwrite project memory even under --force
        if is_memory or not force:
            report.skipped.append(rel_posix)
            return False
        report.updated.append(rel_posix)
        return True
    report.copied.append(rel_posix)
    return True


def _sync_bootstrap_assets(
    agents_dir: Path,
    report: InitReport,
    *,
    force: bool,
    dry_run: bool,
    minimal: bool = False,
) -> None:
    """Copy skills, rule, specialist agents, hooks, and seed memory into `.agents/`."""
    if not BOOTSTRAP_DIR.is_dir():
        report.warnings.append(f"Bootstrap asset directory missing: {BOOTSTRAP_DIR}")
        return
    for src in sorted(BOOTSTRAP_DIR.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(BOOTSTRAP_DIR)
        if minimal and not _should_copy_minimal(rel):
            continue
        rel_posix = rel.as_posix()
        dest = agents_dir / rel
        is_memory = bool(rel.parts and rel.parts[0].casefold() == "memory")
        should_write = _record_asset_write(
            dest, rel_posix, report, force=force, is_memory=is_memory
        )
        if should_write and not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    if not minimal:
        return

    # Minimal rule (keeps terminal-runner and native /plan, /grill-me; drops general skills)
    rule_rel = "rules/buddhi.md"
    rule_dest = agents_dir / rule_rel
    if _record_asset_write(rule_dest, rule_rel, report, force=force) and not dry_run:
        rule_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(MINIMAL_RULE_PATH, rule_dest)

    # Filtered hooks.json referencing only MINIMAL_HOOKS
    hooks_src = BOOTSTRAP_DIR / "hooks.json"
    if hooks_src.is_file():
        hooks_rel = "hooks.json"
        hooks_dest = agents_dir / hooks_rel
        if _record_asset_write(hooks_dest, hooks_rel, report, force=force) and not dry_run:
            raw_hooks = json.loads(hooks_src.read_text(encoding="utf-8"))
            filtered = _filter_hooks_config(raw_hooks, MINIMAL_HOOKS)
            hooks_dest.parent.mkdir(parents=True, exist_ok=True)
            hooks_dest.write_text(json.dumps(filtered, indent=2) + "\n", encoding="utf-8")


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
    """Quote a command path when it contains whitespace."""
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
    repo: Path | None = typer.Option(None, "--repo", help="Target repository root."),  # noqa: B008
    force: bool = typer.Option(
        False, "--force", help="Overwrite existing managed skills, rules, agents, and hooks."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Preview changes without writing or deleting any files."
    ),
    no_graph: bool = typer.Option(False, "--no-graph", help="Skip per-repo code graph build."),
    exclude: bool = typer.Option(False, "--exclude", help="Add .buddhi/ to .git/info/exclude."),
    exclude_all: bool = typer.Option(
        False, "--exclude-all", help="Add .buddhi/ and .agents/ to .git/info/exclude."
    ),
    minimal: bool = typer.Option(
        False,
        "--minimal",
        help="Install only TokenWise, Memory, and Code Graph rule, skills, hooks, and runner.",
    ),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON report."),
) -> None:
    """Bootstrap `.agents/` (skills, rule, specialist agents, hooks, MCP, memory) in a repo."""
    repo_root = (repo or Path.cwd()).resolve()
    agents_dir = repo_root / ".agents"
    report = InitReport(dry_run=dry_run, repo_root=str(repo_root))

    if dry_run:
        if agents_dir.is_dir():
            _cleanup_legacy_and_stale(agents_dir, report, dry_run=True)
        _sync_bootstrap_assets(agents_dir, report, force=force, dry_run=True, minimal=minimal)
        typer.echo(json.dumps(report.to_dict(), indent=2))
        return

    agents_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_legacy_and_stale(agents_dir, report, dry_run=False)
    _sync_bootstrap_assets(agents_dir, report, force=force, dry_run=False, minimal=minimal)
    _harden_hooks_config(agents_dir)
    _merge_mcp_config(agents_dir, repo_root)
    _append_unique_lines(agents_dir / ".gitignore", ["memory.local/", "agent-memory-local/"])
    _append_unique_lines(repo_root / ".buddhi" / ".gitignore", ["graphs/"])

    if exclude or exclude_all:
        excl = _resolve_git_info_exclude(repo_root)
        if excl is not None:
            entries = [".buddhi/", ".agents/"] if exclude_all else [".buddhi/"]
            _append_unique_lines(excl, entries)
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
    agents_count = (
        sum(1 for p in (agents_dir / "agents").iterdir() if p.suffix == ".md")
        if (agents_dir / "agents").is_dir()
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
        agents_count=agents_count,
        warnings=report.warnings,
        graph_summary=graph_summary,
        minimal=minimal,
        console=console,
    )
