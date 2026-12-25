"""Integration tests for `buddhi doctor` read-only diagnostics command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from buddhi.cli.app import app

runner = CliRunner()


def _by_id(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in payload["checks"]}


def test_doctor_uninitialized_repo_fails_and_is_read_only(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "empty_repo"
    repo.mkdir()
    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 1
    checks = _by_id(json.loads(res.output))
    assert checks["project_rule"]["status"] == "fail"
    assert checks["project_skills"]["status"] == "fail"
    assert checks["project_hooks"]["status"] == "fail"
    assert checks["project_mcp_config"]["status"] == "fail"
    assert checks["litert_cli"]["status"] == "warn"
    assert checks["litert_endpoint"]["status"] == "warn"
    assert not (repo / ".agents").exists()
    assert not (repo / ".buddhi").exists()


def test_doctor_initialized_repo_passes_core_checks(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "ready_repo"
    repo.mkdir()
    (repo / "sample.py").write_text("def hello() -> str:\n    return 'hi'\n", encoding="utf-8")
    init_res = runner.invoke(app, ["init", "--repo", str(repo), "--json"])
    assert init_res.exit_code == 0, init_res.output

    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["summary"]["fail"] == 0
    checks = _by_id(payload)
    assert checks["project_rule"]["status"] == "pass"
    assert checks["project_skills"]["status"] == "pass"
    assert checks["project_agents"]["status"] == "pass"
    assert checks["project_hooks"]["status"] == "pass"
    assert checks["project_mcp_config"]["status"] == "pass"
    assert checks["project_code_graph"]["status"] == "pass"
    assert checks["litert_cli"]["status"] == "warn"
    assert checks["litert_endpoint"]["status"] == "warn"


def test_doctor_flags_stale_rule_and_shadowed_native_skill(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "bad_repo"
    repo.mkdir()
    runner.invoke(app, ["init", "--repo", str(repo), "--no-graph", "--json"])
    (repo / ".agents" / "rules" / "buddhi-mcp.md").write_text("# stale\n", encoding="utf-8")
    (repo / ".agents" / "skills" / "plan").mkdir(parents=True)

    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(app, ["doctor", "--repo", str(repo), "--json"])
    assert res.exit_code == 1
    checks = _by_id(json.loads(res.output))
    assert checks["project_stale_rule"]["status"] == "warn"
    assert checks["project_skills"]["status"] == "fail"
