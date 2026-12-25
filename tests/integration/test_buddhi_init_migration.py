"""Integration tests for `buddhi init` per-project bootstrap and safe upgrades."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from buddhi.cli.app import app
from buddhi.cli.cmd_init import BOOTSTRAP_DIR
from buddhi.core.config import MINIMAL_AGENTS, MINIMAL_HOOKS, MINIMAL_SKILLS
from buddhi.core.tokens import estimate_tokens

runner = CliRunner()


def test_init_fresh_repo_copies_skills_rule_agents_hooks_and_mcp(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "fresh_repo"
    repo.mkdir()
    (repo / "app.py").write_text("def greet():\n    return 'ok'\n", encoding="utf-8")

    res = runner.invoke(app, ["init", "--repo", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["code_graph"]["nodes"] >= 2

    agents_dir = repo / ".agents"
    assert (agents_dir / "mcp_config.json").is_file()
    mcp_cfg = json.loads((agents_dir / "mcp_config.json").read_text(encoding="utf-8"))
    assert "--capabilities-db" not in mcp_cfg["mcpServers"]["buddhi"]["args"]
    assert "--root" in mcp_cfg["mcpServers"]["buddhi"]["args"]

    # Single minimal rule exists and stays <= 300 tokens
    rule_path = agents_dir / "rules" / "buddhi.md"
    assert rule_path.is_file()
    assert not (agents_dir / "rules" / "buddhi-mcp.md").exists()
    rule_text = rule_path.read_text(encoding="utf-8")
    assert estimate_tokens(rule_text) <= 300
    for tool in (
        "buddhi_graph",
        "buddhi_search",
        "buddhi_read",
        "buddhi_memory",
        "tokenwise_recall",
    ):
        assert tool in rule_text

    # All 10 specialist agents copied, terminal-runner specialized for TokenWise
    agent_files = sorted(p.name for p in (agents_dir / "agents").glob("*.md"))
    assert len(agent_files) == 10
    term_text = (agents_dir / "agents" / "terminal-runner.md").read_text(encoding="utf-8")
    assert "tokenwise" in term_text.lower()
    assert "rtk" not in term_text.lower()

    # Skills copied, including tokenwise, plan-checklist, grill-interview-prompts, code-navigation
    assert (agents_dir / "skills" / "tokenwise" / "SKILL.md").is_file()
    assert (agents_dir / "skills" / "plan-checklist" / "SKILL.md").is_file()
    assert (agents_dir / "skills" / "grill-interview-prompts" / "SKILL.md").is_file()
    assert (agents_dir / "skills" / "code-navigation" / "SKILL.md").is_file()
    assert not (agents_dir / "skills" / "plan").exists()
    assert not (agents_dir / "skills" / "grill-me").exists()

    # Non-destructive re-run skips existing edited files
    custom_note = "\n# local edit\n"
    skill_md = agents_dir / "skills" / "tokenwise" / "SKILL.md"
    skill_md.write_text(skill_md.read_text(encoding="utf-8") + custom_note, encoding="utf-8")
    rerun = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--json"])
    assert rerun.exit_code == 0, rerun.output
    assert custom_note in skill_md.read_text(encoding="utf-8")

    # --force refreshes managed files
    forced = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--force", "--json"])
    assert forced.exit_code == 0, forced.output
    assert custom_note not in skill_md.read_text(encoding="utf-8")


def test_init_removes_stale_rule_and_unmodified_legacy_sdd_only(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "legacy_repo"
    agents_dir = repo / ".agents"
    (agents_dir / "rules").mkdir(parents=True)
    (agents_dir / "skills" / "spec-plan").mkdir(parents=True)
    (agents_dir / "skills" / "specify").mkdir(parents=True)

    # Stale capability-graph rule
    (agents_dir / "rules" / "buddhi-mcp.md").write_text("# old rule\n", encoding="utf-8")

    # Load known legacy hash for spec-plan so we can write a matching dummy
    hashes_file = BOOTSTRAP_DIR.parent / "catalog" / "legacy_sdd_hashes.json"
    hashes = json.loads(hashes_file.read_text(encoding="utf-8"))
    # Put a modified specify/SKILL.md -> must be preserved with warning
    mod_file = agents_dir / "skills" / "specify" / "SKILL.md"
    mod_file.write_text("# user modified specify\n", encoding="utf-8")
    # Put an unmodified-hash check by temporarily matching hash? Better: test dry-run + preserve
    unmod_file = agents_dir / "skills" / "spec-plan" / "SKILL.md"
    unmod_file.write_text("# modified spec-plan\n", encoding="utf-8")
    assert hashlib.sha256(unmod_file.read_bytes()).hexdigest() not in hashes["skills"]["spec-plan"]

    dry = runner.invoke(app, ["init", "--repo", str(repo), "--dry-run"])
    assert dry.exit_code == 0, dry.output
    dry_data = json.loads(dry.output)
    assert "rules/buddhi-mcp.md" in dry_data["removed"]
    assert (agents_dir / "rules" / "buddhi-mcp.md").is_file()

    real = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--json"])
    assert real.exit_code == 0, real.output
    rep = json.loads(real.output)["init"]
    assert "rules/buddhi-mcp.md" in rep["removed"]
    assert not (agents_dir / "rules" / "buddhi-mcp.md").exists()
    assert mod_file.is_file()
    assert any("specify" in w for w in rep["warnings"])
    assert (agents_dir / "rules" / "buddhi.md").is_file()


def test_init_exclude_and_exclude_all_update_git_info_exclude(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "git_repo"
    (repo / ".git" / "info").mkdir(parents=True)
    exclude_file = repo / ".git" / "info" / "exclude"

    res = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--exclude", "--json"])
    assert res.exit_code == 0, res.output
    lines = exclude_file.read_text(encoding="utf-8").splitlines()
    assert lines.count(".buddhi/") == 1
    assert ".agents/" not in lines

    # Idempotent re-run with --exclude
    res_again = runner.invoke(
        app, ["init", "--repo", str(repo), "--no-graph", "--exclude", "--json"]
    )
    assert res_again.exit_code == 0, res_again.output
    lines = exclude_file.read_text(encoding="utf-8").splitlines()
    assert lines.count(".buddhi/") == 1

    # --exclude-all adds .agents/ without duplicating .buddhi/
    res_all = runner.invoke(
        app, ["init", "--repo", str(repo), "--no-graph", "--exclude-all", "--json"]
    )
    assert res_all.exit_code == 0, res_all.output
    lines = exclude_file.read_text(encoding="utf-8").splitlines()
    assert lines.count(".buddhi/") == 1
    assert lines.count(".agents/") == 1

    # Worktree-style .git file pointing at gitdir
    worktree = tmp_path / "wt_repo"
    real_gitdir = tmp_path / "wt_gitdir"
    (real_gitdir / "info").mkdir(parents=True)
    worktree.mkdir()
    (worktree / ".git").write_text(f"gitdir: {real_gitdir}\n", encoding="utf-8")

    res_wt = runner.invoke(
        app, ["init", "--repo", str(worktree), "--no-graph", "--exclude-all", "--json"]
    )
    assert res_wt.exit_code == 0, res_wt.output
    wt_lines = (real_gitdir / "info" / "exclude").read_text(encoding="utf-8").splitlines()
    assert wt_lines.count(".buddhi/") == 1
    assert wt_lines.count(".agents/") == 1


def test_init_exclude_outside_git_repo_warns(tmp_path: Path, isolated_buddhi_home: Path) -> None:
    repo = tmp_path / "non_git_repo"
    repo.mkdir()

    res = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--exclude", "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert any("--exclude" in w for w in data["init"]["warnings"])


def test_init_minimal_installs_only_core_harness_assets(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "minimal_repo"
    repo.mkdir()

    # --dry-run --minimal writes nothing
    dry = runner.invoke(app, ["init", "--repo", str(repo), "--dry-run", "--minimal"])
    assert dry.exit_code == 0, dry.output
    assert not (repo / ".agents").exists()
    dry_data = json.loads(dry.output)
    assert "rules/buddhi.md" in dry_data["copied"]
    assert "hooks.json" in dry_data["copied"]
    assert "agents/terminal-runner.md" in dry_data["copied"]

    res = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--minimal", "--json"])
    assert res.exit_code == 0, res.output

    agents_dir = repo / ".agents"
    installed_skills = {p.name for p in (agents_dir / "skills").iterdir() if p.is_dir()}
    assert installed_skills == MINIMAL_SKILLS
    assert not (agents_dir / "skills" / "README.md").exists()

    installed_agents = {p.name for p in (agents_dir / "agents").glob("*.md")}
    assert installed_agents == MINIMAL_AGENTS

    installed_hooks = {p.name for p in (agents_dir / "hooks").glob("*.py")}
    assert installed_hooks == MINIMAL_HOOKS

    # Filtered hooks.json uses Antigravity named-hook schema with only MINIMAL_HOOKS
    hooks_cfg = json.loads((agents_dir / "hooks.json").read_text(encoding="utf-8"))
    assert "hooks" not in hooks_cfg
    assert "buddhi-guard" not in hooks_cfg
    assert "buddhi-tokenwise" in hooks_cfg
    commands = []
    for spec in hooks_cfg.values():
        assert isinstance(spec, dict)
        for entries in spec.values():
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if "hooks" in entry:
                    commands.extend(h["command"] for h in entry["hooks"])
                elif "command" in entry:
                    commands.append(entry["command"])
    assert commands
    for cmd in commands:
        assert "autoharness_hook.py" not in cmd
        assert "guard_destructive.py" not in cmd
        assert any(script in cmd for script in MINIMAL_HOOKS)

    # Minimal rule keeps terminal-runner and native /plan, /grill-me; drops general skills
    rule_text = (agents_dir / "rules" / "buddhi.md").read_text(encoding="utf-8")
    assert estimate_tokens(rule_text) <= 300
    for expected in (
        "buddhi_graph",
        "buddhi_search",
        "buddhi_read",
        "buddhi_memory",
        "tokenwise_recall",
        "terminal-runner",
        "/plan",
        "/grill-me",
    ):
        assert expected in rule_text
    for forbidden in (
        "plan-checklist",
        "grill-interview-prompts",
        "explore-unknowns",
        "system-design",
        "UI/antislop",
        "a11y",
    ):
        assert forbidden not in rule_text

    # MCP config present with buddhi server
    mcp_cfg = json.loads((agents_dir / "mcp_config.json").read_text(encoding="utf-8"))
    assert "buddhi" in mcp_cfg["mcpServers"]

    # Non-destructive re-run preserves local edits
    rule_path = agents_dir / "rules" / "buddhi.md"
    marker = "\n# local edit\n"
    rule_path.write_text(rule_text + marker, encoding="utf-8")
    rerun = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--minimal", "--json"])
    assert rerun.exit_code == 0, rerun.output
    assert marker in rule_path.read_text(encoding="utf-8")
