"""Integration tests for `buddhi init` v3.0 bootstrap and safe legacy cleanup."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from buddhi.cli.app import app
from buddhi.cli.cmd_init import LEGACY_MANIFEST_PATH, POST_COMMIT_BEGIN
from buddhi.core.tokens import estimate_tokens

runner = CliRunner()


def test_init_fresh_repo_installs_v3_assets_and_post_commit_hook(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "fresh_repo"
    (repo / ".git" / "hooks").mkdir(parents=True)
    (repo / "app.py").write_text("def greet():\n    return 'ok'\n", encoding="utf-8")

    res = runner.invoke(app, ["init", "--repo", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["code_graph"]["nodes"] >= 2

    agents_dir = repo / ".agents"
    assert (agents_dir / "skills" / "a11y" / "SKILL.md").is_file()
    assert sorted(p.name for p in (agents_dir / "skills").iterdir() if p.is_dir()) == ["a11y"]
    assert not (agents_dir / "agents").exists()
    assert not (agents_dir / "memory").exists()

    rule_path = agents_dir / "rules" / "buddhi.md"
    assert rule_path.is_file()
    rule_text = rule_path.read_text(encoding="utf-8")
    assert estimate_tokens(rule_text) <= 300
    assert "buddhi_get_context" in rule_text
    assert "buddhi_impact_analysis" in rule_text

    hooks_cfg = json.loads((agents_dir / "hooks.json").read_text(encoding="utf-8"))
    assert "buddhi-graph" in hooks_cfg
    assert "buddhi-guard" not in hooks_cfg
    assert "buddhi-tokenwise" not in hooks_cfg
    assert sorted(p.name for p in (agents_dir / "hooks").glob("*.py")) == ["graph_context.py"]

    mcp_cfg = json.loads((agents_dir / "mcp_config.json").read_text(encoding="utf-8"))
    assert "buddhi" in mcp_cfg["mcpServers"]
    assert "--root" in mcp_cfg["mcpServers"]["buddhi"]["args"]

    post_commit = repo / ".git" / "hooks" / "post-commit"
    assert post_commit.is_file()
    assert POST_COMMIT_BEGIN in post_commit.read_text(encoding="utf-8")

    # Non-destructive re-run keeps local edits and does not duplicate post-commit block
    custom_note = "\n# local edit\n"
    skill_md = agents_dir / "skills" / "a11y" / "SKILL.md"
    skill_md.write_text(skill_md.read_text(encoding="utf-8") + custom_note, encoding="utf-8")
    rerun = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--json"])
    assert rerun.exit_code == 0, rerun.output
    assert custom_note in skill_md.read_text(encoding="utf-8")
    assert post_commit.read_text(encoding="utf-8").count(POST_COMMIT_BEGIN) == 1

    # --force refreshes managed files
    forced = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--force", "--json"])
    assert forced.exit_code == 0, forced.output
    assert custom_note not in skill_md.read_text(encoding="utf-8")


def test_init_cleans_v1_dot_agent_backs_up_modified_and_preserves_a11y(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "legacy_repo"
    dot_agent = repo / ".agent"
    dot_agents = repo / ".agents"

    # Load manifest to craft exact-hash and modified-hash fixtures
    manifest = json.loads(LEGACY_MANIFEST_PATH.read_text(encoding="utf-8"))
    files_map: dict[str, list[str]] = manifest["files"]

    # 1. v1.1.0 .agent/ modified legacy file -> should be backed up & .agent/ emptied
    v1_key = ".agent/skills/specify/SKILL.md"
    assert v1_key in files_map
    v1_file = repo / v1_key
    v1_file.parent.mkdir(parents=True, exist_ok=True)
    v1_file.write_text("# user edited legacy v1 specify\n", encoding="utf-8")

    # 2. v2.0.0 .agents/ modified legacy file -> should be backed up
    v2_key = ".agents/skills/tokenwise/SKILL.md"
    assert v2_key in files_map
    v2_file = repo / v2_key
    v2_file.parent.mkdir(parents=True, exist_ok=True)
    v2_file.write_text("# user edited legacy v2 tokenwise\n", encoding="utf-8")

    # 3. Unknown user file -> must remain untouched
    custom_file = dot_agents / "skills" / "my-custom" / "SKILL.md"
    custom_file.parent.mkdir(parents=True, exist_ok=True)
    custom_file.write_text("# custom skill\n", encoding="utf-8")

    # 4. a11y skill -> whitelisted, never flagged as legacy
    a11y_file = dot_agents / "skills" / "a11y" / "SKILL.md"
    a11y_file.parent.mkdir(parents=True, exist_ok=True)
    a11y_file.write_text("# preserved a11y\n", encoding="utf-8")

    # Dry run does not mutate disk
    dry = runner.invoke(app, ["init", "--repo", str(repo), "--dry-run"])
    assert dry.exit_code == 0, dry.output
    dry_data = json.loads(dry.output)
    assert v1_key in dry_data["backed_up"]
    assert v2_key in dry_data["backed_up"]
    assert v1_file.is_file()
    assert v2_file.is_file()

    # Real run backs up modified legacy files, prunes empty .agent/, keeps custom & a11y
    real = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--yes", "--json"])
    assert real.exit_code == 0, real.output
    rep = json.loads(real.output)["init"]
    assert v1_key in rep["backed_up"]
    assert v2_key in rep["backed_up"]
    assert not v1_file.exists()
    assert not v2_file.exists()
    assert not dot_agent.exists()
    assert custom_file.is_file()
    assert a11y_file.read_text(encoding="utf-8") == "# preserved a11y\n"

    backups = list((repo / ".buddhi" / "legacy-backup").rglob("SKILL.md"))
    backup_rels = {p.as_posix() for p in backups}
    assert any(p.endswith(v1_key) for p in backup_rels)
    assert any(p.endswith(v2_key) for p in backup_rels)


def test_init_no_clean_legacy_and_exact_hash_removal(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "exact_repo"
    # Create an exact-hash match using a temporary manifest copy
    target = repo / ".agents" / "skills" / "old-skill" / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# exact legacy\n", encoding="utf-8")

    import hashlib

    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    custom_manifest = tmp_path / "manifest.json"
    custom_manifest.write_text(
        json.dumps(
            {
                "whitelist": [".agents/skills/a11y/**"],
                "files": {".agents/skills/old-skill/SKILL.md": [digest]},
            }
        ),
        encoding="utf-8",
    )

    from buddhi.cli import cmd_init

    old_path = cmd_init.LEGACY_MANIFEST_PATH
    cmd_init.LEGACY_MANIFEST_PATH = custom_manifest
    try:
        skipped = runner.invoke(
            app, ["init", "--repo", str(repo), "--no-graph", "--no-clean-legacy", "--json"]
        )
        assert skipped.exit_code == 0, skipped.output
        assert target.is_file()

        cleaned = runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--json"])
        assert cleaned.exit_code == 0, cleaned.output
        rep = json.loads(cleaned.output)["init"]
        assert ".agents/skills/old-skill/SKILL.md" in rep["removed"]
        assert not target.exists()
        assert not (repo / ".agents" / "skills" / "old-skill").exists()
    finally:
        cmd_init.LEGACY_MANIFEST_PATH = old_path


def test_cli_help_lists_only_v3_commands() -> None:
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0, res.output
    for expected in ("init", "sync", "query", "view", "tour", "metrics", "doctor", "mcp"):
        assert expected in res.output
    for removed in ("tokenwise", "generate"):
        assert removed not in res.output
