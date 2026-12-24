"""Integration tests for `buddhi init` fresh bootstrap and legacy v1.1.0 migration (SC-006)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.app import app
from buddhi.core.config import LEGACY_SDD_SKILLS
from buddhi.core.paths import repo_scope_for
from buddhi.core.tokens import estimate_tokens

runner = CliRunner()


def test_init_fresh_repo_creates_global_db_and_master_rule_only(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "fresh_repo"
    repo.mkdir()
    (repo / "app.py").write_text("def greet():\n    return 'ok'\n")

    res = runner.invoke(
        app,
        [
            "init",
            "--repo",
            str(repo),
            "--global-db",
            str(isolated_buddhi_home / "capabilities.db"),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["seed"]["seeded"] >= 60
    assert data["code_graph"]["nodes"] >= 2
    assert (repo / ".agents" / "mcp_config.json").is_file()

    # Master rule exists, stays compact (<=250 tokens), and names all 3 tools
    rule_path = repo / ".agents" / "rules" / "buddhi-mcp.md"
    assert rule_path.is_file()
    rule_text = rule_path.read_text(encoding="utf-8")
    assert estimate_tokens(rule_text) <= 250
    for tool in (
        "buddhi_discover_capabilities",
        "buddhi_load_capabilities",
        "buddhi_set_state",
    ):
        assert tool in rule_text

    # Zero on-disk skills or SDD templates installed
    assert not (repo / ".agents" / "skills").exists()
    assert not (repo / ".agents" / "templates").exists()


def test_init_dry_run_and_safe_legacy_migration_and_hash_checked_sdd_purge(
    v1_1_0_repo: Path, isolated_buddhi_home: Path
) -> None:
    db_path = isolated_buddhi_home / "capabilities.db"

    # Modify one legacy SDD skill to verify hash-mismatch preservation with warning
    modified_sdd = v1_1_0_repo / ".agents" / "skills" / "specify" / "SKILL.md"
    modified_sdd.write_text(
        modified_sdd.read_text(encoding="utf-8") + "\n# User customization\n",
        encoding="utf-8",
    )

    # 1. Dry-run makes zero mutations
    dry = runner.invoke(
        app,
        ["init", "--repo", str(v1_1_0_repo), "--global-db", str(db_path), "--dry-run"],
    )
    assert dry.exit_code == 0, dry.output
    dry_report = json.loads(dry.output)
    assert dry_report["dry_run"] is True
    assert not db_path.exists()
    assert (v1_1_0_repo / ".agents" / "skills" / "deploy-custom" / "SKILL.md").is_file()
    assert (v1_1_0_repo / ".agents" / "skills" / "spec-plan" / "SKILL.md").is_file()
    assert any("spec-plan" in r for r in dry_report["removed"])

    # 2. Real migration
    mig = runner.invoke(
        app,
        ["init", "--repo", str(v1_1_0_repo), "--global-db", str(db_path), "--exclude", "--json"],
    )
    assert mig.exit_code == 0, mig.output
    mig_data = json.loads(mig.output)
    rep = mig_data["migration"]

    # Custom skill imported with repo scope
    store = CapabilityStore(db_path)
    scope = repo_scope_for(v1_1_0_repo)
    custom = store.resolve_by_type_name("skill", "deploy-custom", repo_scope=scope)
    assert custom is not None and custom.origin == "migrated"

    # Legacy SDD skills are NOT imported into repo scope
    assert store.resolve_by_type_name("skill", "spec-plan", repo_scope=scope) is None

    # Modified legacy SDD skill preserved with warning
    assert modified_sdd.is_file()
    assert any("specify" in w for w in rep["warnings"])

    # Unmodified legacy SDD skills purged
    for sdd in LEGACY_SDD_SKILLS:
        if sdd == "specify":
            continue
        assert not (v1_1_0_repo / ".agents" / "skills" / sdd).exists(), f"{sdd} should be purged"

    # Unmodified legacy SDD templates purged
    assert not (v1_1_0_repo / ".agents" / "templates").exists()

    # Malformed skill preserved on disk with warning
    assert (v1_1_0_repo / ".agents" / "skills" / "broken-skill" / "SKILL.md").is_file()
    assert any("broken-skill" in m["path"] for m in rep["skipped_malformed"])

    # Migrated non-SDD files removed; master rule written
    assert not (v1_1_0_repo / ".agents" / "skills" / "deploy-custom").exists()
    assert not (v1_1_0_repo / ".agents" / "skills" / "ask").exists()
    assert (v1_1_0_repo / ".agents" / "rules" / "buddhi-mcp.md").is_file()

    # `.git/info/exclude` contains `.buddhi/`
    excl = (v1_1_0_repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert ".buddhi/" in excl

    # 3. Idempotent re-run
    count_before = store.validate_integrity()["capabilities"]
    rerun = runner.invoke(
        app,
        ["init", "--repo", str(v1_1_0_repo), "--global-db", str(db_path), "--json"],
    )
    assert rerun.exit_code == 0, rerun.output
    assert store.validate_integrity()["capabilities"] == count_before
