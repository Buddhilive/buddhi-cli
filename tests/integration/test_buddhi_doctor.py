"""Integration tests for `buddhi doctor` read-only diagnostics command."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from buddhi.cli.app import app

runner = CliRunner()


def _init_repo(repo: Path, global_db: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "sample.py").write_text("def hello() -> str:\n    return 'hi'\n", encoding="utf-8")
    res = runner.invoke(
        app,
        ["init", "--repo", str(repo), "--global-db", str(global_db), "--json"],
    )
    assert res.exit_code == 0, res.output


def _by_id(payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in payload["checks"]}


def test_doctor_uninitialized_repo_fails_and_is_read_only(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "empty_repo"
    repo.mkdir()
    db_path = isolated_buddhi_home / "capabilities.db"

    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path), "--json"],
    )
    assert res.exit_code == 1
    payload = json.loads(res.output)
    assert payload["ok"] is False
    checks = _by_id(payload)
    assert checks["global_db_exists"]["status"] == "fail"
    assert checks["project_rule"]["status"] == "fail"
    assert checks["project_hooks"]["status"] == "fail"
    assert checks["project_mcp_config"]["status"] == "fail"
    assert checks["project_code_graph"]["status"] == "fail"
    assert checks["litert_cli"]["status"] == "warn"
    assert checks["litert_endpoint"]["status"] == "warn"
    assert "buddhi init" in (checks["global_db_exists"]["fix"] or "")
    assert "buddhi generate" in (checks["project_code_graph"]["fix"] or "")

    # Strictly read-only: must not create DB or .buddhi/
    assert not db_path.exists()
    assert not (repo / ".buddhi").exists()
    assert not (repo / ".agents").exists()


def test_doctor_initialized_repo_warns_on_missing_litert_by_default(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "ready_repo"
    db_path = isolated_buddhi_home / "capabilities.db"
    _init_repo(repo, db_path)

    monkeypatch.delenv("BUDDHI_EMBEDDINGS", raising=False)
    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path), "--json"],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["ok"] is True
    assert payload["embeddings_enabled"] is False
    assert payload["summary"]["fail"] == 0
    assert payload["summary"]["warn"] == 2
    checks = _by_id(payload)
    assert checks["global_db_exists"]["status"] == "pass"
    assert checks["global_db_integrity"]["status"] == "pass"
    assert checks["global_catalog_seeded"]["status"] == "pass"
    assert checks["project_rule"]["status"] == "pass"
    assert checks["project_hooks"]["status"] == "pass"
    assert checks["project_mcp_config"]["status"] == "pass"
    assert checks["project_code_graph"]["status"] == "pass"
    assert checks["litert_cli"]["status"] == "warn"
    assert "LiteRT-LM" in (checks["litert_cli"]["fix"] or "")
    assert checks["litert_endpoint"]["status"] == "warn"


def test_doctor_fails_when_embeddings_enabled_and_litert_missing(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "emb_repo"
    db_path = isolated_buddhi_home / "capabilities.db"
    _init_repo(repo, db_path)

    monkeypatch.setenv("BUDDHI_EMBEDDINGS", "1")
    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Connection refused"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path), "--json"],
    )
    assert res.exit_code == 1
    payload = json.loads(res.output)
    assert payload["ok"] is False
    assert payload["embeddings_enabled"] is True
    checks = _by_id(payload)
    assert checks["litert_cli"]["status"] == "fail"
    assert checks["litert_endpoint"]["status"] == "fail"


def test_doctor_all_pass_when_litert_available(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "full_repo"
    db_path = isolated_buddhi_home / "capabilities.db"
    _init_repo(repo, db_path)

    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor.shutil.which",
        lambda cmd: "/usr/local/bin/litert-lm" if cmd == "litert-lm" else None,
    )
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (True, "Reachable at http://127.0.0.1:8080 (HTTP 200)"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path), "--json"],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["ok"] is True
    assert payload["summary"]["warn"] == 0
    assert payload["summary"]["fail"] == 0


def test_doctor_detects_corrupt_mcp_config_and_missing_hook_script(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "broken_repo"
    db_path = isolated_buddhi_home / "capabilities.db"
    _init_repo(repo, db_path)

    (repo / ".agents" / "mcp_config.json").write_text("{not valid json", encoding="utf-8")
    missing_script = repo / ".agents" / "hooks" / "rtk_hook.py"
    if missing_script.is_file():
        missing_script.unlink()

    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path), "--json"],
    )
    assert res.exit_code == 1
    checks = _by_id(json.loads(res.output))
    assert checks["project_mcp_config"]["status"] == "fail"
    assert checks["project_hooks"]["status"] == "warn"
    assert "rtk_hook.py" in checks["project_hooks"]["detail"]


def test_doctor_rich_output_smoke(
    tmp_path: Path, isolated_buddhi_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "rich_repo"
    db_path = isolated_buddhi_home / "capabilities.db"
    _init_repo(repo, db_path)

    monkeypatch.setattr("buddhi.cli.cmd_doctor.shutil.which", lambda _cmd: None)
    monkeypatch.setattr(
        "buddhi.cli.cmd_doctor._probe_litert_endpoint",
        lambda _cfg: (False, "Unreachable in test"),
    )

    res = runner.invoke(
        app,
        ["doctor", "--repo", str(repo), "--global-db", str(db_path)],
    )
    assert res.exit_code == 0, res.output
    for expected in (
        "BuddhiAI v2.0.0 Doctor",
        "Global Capability Graph",
        "Project Installation",
        "LiteRT-LM (Recommended)",
        "Recommended Fixes",
        "litert-lm serve",
    ):
        assert expected in res.output
