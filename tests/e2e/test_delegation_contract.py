"""E2E contract tests for ``buddhi_delegate_task`` pass & escalation (Phase 5 / US2)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import requires_sqlite_vec

from buddhi.daemon.litert_adapter import LiteRTLMAdapter, MockLiteRTAdapter
from buddhi.mcp.tools.delegate import delegate_task_dict

_MAX_ESCALATION_OUTPUT_CHARS = 2000


def _patch_json(path: str, search: str, replace: str) -> str:
    return json.dumps(
        {"patches": [{"path": path, "search": search, "replace": replace}]}
    )


def _seed_buggy_calc_repo(workspace: Path) -> str:
    """Create ``calc.py`` with an intentional defect and a failing pytest test."""
    (workspace / "calc.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a - b\n",
        encoding="utf-8",
    )
    (workspace / "test_calc.py").write_text(
        "from calc import add\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "add", "calc.py", "test_calc.py"],
        cwd=str(workspace),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "commit", "-m", "add buggy calc module"],
        cwd=str(workspace),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return (
        f'"{sys.executable}" -m pytest test_calc.py -q'
        if sys.platform == "win32"
        else f"{sys.executable} -m pytest test_calc.py -q"
    )


@requires_sqlite_vec
def test_delegation_contract_pass_path(tmp_git_workspace: Path) -> None:
    from buddhi.core.db import CoreDatabase

    verify_cmd = _seed_buggy_calc_repo(tmp_git_workspace)
    adapter = MockLiteRTAdapter(
        responses=[_patch_json("calc.py", "return a - b", "return a + b")]
    )

    result = delegate_task_dict(
        goal="Fix add() in calc.py so it returns the sum",
        verify_cmd=verify_cmd,
        target_files=["calc.py"],
        max_attempts=3,
        parent_source="antigravity_mcp",
        root_path=tmp_git_workspace,
        adapter=adapter,
        force_in_process=True,
    )

    assert result["status"] == "passed"
    assert result["attempts"] == 1
    assert result["diff_summary"]
    assert "return a + b" in result["diff_summary"]
    assert (
        "1 passed" in result["verification_output"]
        or "passed" in result["verification_output"].lower()
    )

    with CoreDatabase(tmp_git_workspace, embedding_dim=768) as db:
        row = db.conn.execute(
            "SELECT status, attempts, parent_source, last_diff FROM task_runs WHERE id = ?",
            (result["task_id"],),
        ).fetchone()
    assert row is not None
    assert str(row["status"]) == "passed"
    assert int(row["attempts"]) == 1
    assert str(row["parent_source"]) == "antigravity_mcp"
    assert "return a + b" in str(row["last_diff"])


@requires_sqlite_vec
def test_delegation_contract_escalation_path(tmp_git_workspace: Path) -> None:
    from buddhi.core.db import CoreDatabase

    (tmp_git_workspace / "impossible.py").write_text("X = 0\n", encoding="utf-8")
    (tmp_git_workspace / "test_impossible.py").write_text(
        "def test_impossible() -> None:\n"
        "    print('noisy_failure_line ' * 300)\n"
        "    assert False, 'unsolvable constraint'\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "add", "impossible.py", "test_impossible.py"],
        cwd=str(tmp_git_workspace),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["git", "commit", "-m", "add impossible test"],
        cwd=str(tmp_git_workspace),
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    verify_cmd = (
        f'"{sys.executable}" -m pytest test_impossible.py -q'
        if sys.platform == "win32"
        else f"{sys.executable} -m pytest test_impossible.py -q"
    )
    adapter = MockLiteRTAdapter(
        responses=[
            _patch_json("impossible.py", "X = 0", "X = 1"),
            _patch_json("impossible.py", "X = 1", "X = 2"),
        ]
    )

    result = delegate_task_dict(
        goal="Make impossible test pass without editing the test",
        verify_cmd=verify_cmd,
        target_files=["impossible.py"],
        max_attempts=2,
        parent_source="antigravity_mcp",
        root_path=tmp_git_workspace,
        adapter=adapter,
        force_in_process=True,
    )

    assert result["status"] == "escalated"
    assert result["attempts"] == 2
    assert len(result["verification_output"]) <= _MAX_ESCALATION_OUTPUT_CHARS

    with CoreDatabase(tmp_git_workspace, embedding_dim=768) as db:
        row = db.conn.execute(
            "SELECT status, attempts, last_error_summary FROM task_runs WHERE id = ?",
            (result["task_id"],),
        ).fetchone()
    assert row is not None
    assert str(row["status"]) == "escalated"
    assert int(row["attempts"]) == 2
    assert len(str(row["last_error_summary"])) <= _MAX_ESCALATION_OUTPUT_CHARS


@pytest.mark.live_litert
@requires_sqlite_vec
def test_live_litert_delegation_smoke(tmp_git_workspace: Path) -> None:
    if os.environ.get("BUDDHI_LIVE_LITERT") != "1":
        pytest.skip(
            "Set BUDDHI_LIVE_LITERT=1 with Gemma 4 E4B weights to run live smoke test"
        )
    if not os.environ.get("BUDDHI_LITERT_BIN") or not os.environ.get(
        "BUDDHI_MODEL_PATH"
    ):
        pytest.skip(
            "BUDDHI_LITERT_BIN and BUDDHI_MODEL_PATH must be set for live smoke test"
        )

    verify_cmd = _seed_buggy_calc_repo(tmp_git_workspace)
    result = delegate_task_dict(
        goal="Fix add() in calc.py so it returns a + b",
        verify_cmd=verify_cmd,
        target_files=["calc.py"],
        max_attempts=3,
        parent_source="antigravity_mcp",
        root_path=tmp_git_workspace,
        adapter=LiteRTLMAdapter(),
        force_in_process=True,
    )
    assert result["status"] in ("passed", "escalated")
