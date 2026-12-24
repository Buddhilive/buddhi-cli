"""Integration tests for `buddhi init` fresh bootstrap and legacy v1.1.0 migration (SC-006)."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from buddhi.capabilities.store import CapabilityStore
from buddhi.cli.app import app
from buddhi.core.config import SDD_SKILLS
from buddhi.core.paths import repo_scope_for

runner = CliRunner()


def test_init_fresh_repo_creates_global_db_and_minimal_bootstrap(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "fresh_repo"
    repo.mkdir()
    (repo / "app.py").write_text("def greet():\n    return 'ok'\n")

    res = runner.invoke(
        app,
        ["init", "--repo", str(repo), "--global-db", str(isolated_buddhi_home / "capabilities.db"), "--json"],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert data["seed"]["seeded"] >= 60
    assert data["code_graph"]["nodes"] >= 2
    assert (repo / ".agents" / "rules" / "buddhi-mcp.md").is_file()
    assert (repo / ".agents" / "mcp_config.json").is_file()
    for sdd in SDD_SKILLS:
        assert (repo / ".agents" / "skills" / sdd / "SKILL.md").is_file()


def test_init_dry_run_and_safe_legacy_migration_and_idempotency(
    v1_1_0_repo: Path, isolated_buddhi_home: Path
) -> None:
    db_path = isolated_buddhi_home / "capabilities.db"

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
    assert (v1_1_0_repo / ".agents" / "skills" / "ask" / "SKILL.md").is_file()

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

    # Malformed skill preserved on disk with warning
    assert (v1_1_0_repo / ".agents" / "skills" / "broken-skill" / "SKILL.md").is_file()
    assert any("broken-skill" in m["path"] for m in rep["skipped_malformed"])

    # Migrated non-SDD files removed; all 8 SDD skills preserved
    assert not (v1_1_0_repo / ".agents" / "skills" / "deploy-custom").exists()
    assert not (v1_1_0_repo / ".agents" / "skills" / "ask").exists()
    for sdd in SDD_SKILLS:
        assert (v1_1_0_repo / ".agents" / "skills" / sdd / "SKILL.md").is_file()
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
