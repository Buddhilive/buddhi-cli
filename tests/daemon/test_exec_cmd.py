"""CLI tests for ``buddhi exec --json`` and ``--json-result`` (US4 / SC-005)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import make_py_verify_cmd, requires_sqlite_vec
from typer.testing import CliRunner

from buddhi.cli import app as cli_app
from buddhi.commands import exec_cmd as exec_mod
from buddhi.daemon.litert_adapter import MockLiteRTAdapter


@requires_sqlite_vec
def test_exec_json_ndjson_and_result_pass(
    monkeypatch: pytest.MonkeyPatch, tmp_git_workspace: Path
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[
            json.dumps(
                {
                    "patches": [
                        {
                            "path": "target.py",
                            "search": "VALUE = 1",
                            "replace": "VALUE = 55",
                        }
                    ]
                }
            )
        ]
    )
    monkeypatch.setattr(exec_mod, "_resolve_adapter", lambda: adapter)
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; assert 'VALUE = 55' in Path('target.py').read_text(encoding='utf-8')"
    )

    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        [
            "exec",
            "--goal",
            "Set VALUE to 55",
            "--verify",
            verify_cmd,
            "--files",
            "target.py",
            "--json",
            "--json-result",
            "--workspace",
            str(tmp_git_workspace),
        ],
    )
    assert res.exit_code == 0
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
    assert len(lines) >= 2
    parsed = [json.loads(ln) for ln in lines]
    final = parsed[-1]
    assert final["type"] == "result"
    assert final["status"] == "passed"
    assert final["stopReason"] == "verified"
    assert final["exitCode"] == 0
    for key in ("sessionId", "turnId", "model", "effort", "workspace", "finalText"):
        assert key in final


@requires_sqlite_vec
def test_exec_escalated_returns_exit_code_1(
    monkeypatch: pytest.MonkeyPatch, tmp_git_workspace: Path
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[
            json.dumps(
                {
                    "patches": [
                        {
                            "path": "target.py",
                            "search": "VALUE = 1",
                            "replace": "VALUE = 2",
                        }
                    ]
                }
            )
        ]
    )
    monkeypatch.setattr(exec_mod, "_resolve_adapter", lambda: adapter)
    verify_cmd = make_py_verify_cmd("import sys; sys.exit(1)")

    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        [
            "exec",
            "--goal",
            "Always fail",
            "--verify",
            verify_cmd,
            "--files",
            "target.py",
            "--max-attempts",
            "1",
            "--json-result",
            "--workspace",
            str(tmp_git_workspace),
        ],
    )
    assert res.exit_code == 1
    final = json.loads(res.stdout.strip())
    assert final["type"] == "result"
    assert final["status"] == "escalated"
    assert final["exitCode"] == 1


@requires_sqlite_vec
def test_exec_keyboard_interrupt_returns_130(
    monkeypatch: pytest.MonkeyPatch, tmp_git_workspace: Path
) -> None:
    class _InterruptAdapter(MockLiteRTAdapter):
        async def generate(self, window, *, on_token=None, timeout=120.0):  # type: ignore[override]
            raise KeyboardInterrupt

    monkeypatch.setattr(exec_mod, "_resolve_adapter", lambda: _InterruptAdapter())
    runner = CliRunner()
    res = runner.invoke(
        cli_app,
        [
            "exec",
            "--goal",
            "Interrupt me",
            "--verify",
            make_py_verify_cmd("import sys; sys.exit(0)"),
            "--files",
            "target.py",
            "--json-result",
            "--workspace",
            str(tmp_git_workspace),
        ],
    )
    assert res.exit_code == 130
    final = json.loads(res.stdout.strip())
    assert final["status"] == "interrupted"
    assert final["exitCode"] == 130
