"""Integration tests for `buddhi doctor` v3.0 read-only diagnostics command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from buddhi.cli.app import app

runner = CliRunner()


def _by_id(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in payload["checks"]}


def test_doctor_uninitialized_repo_fails_and_is_read_only(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "empty_repo"
    repo.mkdir()

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 1
    checks = _by_id(json.loads(res.output))
    assert set(checks.keys()) == {
        "code_graph",
        "git_post_commit_hook",
        "a11y_skill",
        "mcp_config",
        "trm_model",
    }
    assert checks["code_graph"]["status"] == "fail"
    assert checks["git_post_commit_hook"]["status"] == "warn"
    assert checks["a11y_skill"]["status"] == "fail"
    assert checks["mcp_config"]["status"] == "fail"
    assert checks["trm_model"]["status"] in {"pass", "warn"}
    assert not (repo / ".agents").exists()
    assert not (repo / ".buddhi").exists()


def test_doctor_initialized_repo_passes_all_four_checks(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "ready_repo"
    (repo / ".git" / "hooks").mkdir(parents=True)
    (repo / "sample.py").write_text("def hello() -> str:\n    return 'hi'\n", encoding="utf-8")
    init_res = runner.invoke(app, ["init", "--repo", str(repo), "--json"])
    assert init_res.exit_code == 0, init_res.output

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["summary"]["fail"] == 0
    checks = _by_id(payload)
    assert checks["code_graph"]["status"] == "pass"
    assert checks["git_post_commit_hook"]["status"] == "pass"
    assert checks["a11y_skill"]["status"] == "pass"
    assert checks["mcp_config"]["status"] == "pass"
    assert checks["trm_model"]["status"] in {"pass", "warn"}


def test_doctor_flags_missing_a11y_and_invalid_mcp_config(
    tmp_path: Path, isolated_buddhi_home: Path
) -> None:
    repo = tmp_path / "bad_repo"
    (repo / ".agents").mkdir(parents=True)
    (repo / ".agents" / "mcp_config.json").write_text("{not-json", encoding="utf-8")

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 1
    checks = _by_id(json.loads(res.output))
    assert checks["a11y_skill"]["status"] == "fail"
    assert checks["mcp_config"]["status"] == "fail"
