"""Tests for v3.0 Antigravity graph_context.py hook (PreToolUse, PostToolUse, streak, spool)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from buddhi.cli.cmd_init import _harden_hooks_config
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.paths import code_graph_db_path, compute_repo_id
from buddhi.metrics import MetricsStore, is_duckdb_available

HOOK_SCRIPT = (
    Path(__file__).resolve().parent.parent.parent
    / "src"
    / "buddhi"
    / "assets"
    / "bootstrap"
    / "hooks"
    / "graph_context.py"
)


def _create_repo(root: Path) -> Path:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / ".buddhi").mkdir(parents=True, exist_ok=True)
    (root / "src" / "app.py").write_text(
        "def helper() -> int:\n    return 1\n\ndef entry() -> int:\n    return helper()\n",
        encoding="utf-8",
    )
    # Create a >300 line file for skeleton soft-redirect test
    big_lines = ["def big_fn(x: int) -> int:", "    return x + 1", ""] * 120
    (root / "src" / "big.py").write_text("\n".join(big_lines), encoding="utf-8")
    build_code_graph(
        root,
        db_path=code_graph_db_path(root),
        include_git_history=False,
        register=False,
    )
    return root


def _install_hook(repo: Path) -> Path:
    installed_hook = repo / ".agents" / "hooks" / "graph_context.py"
    installed_hook.parent.mkdir(parents=True, exist_ok=True)
    installed_hook.write_text(HOOK_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    return installed_hook


def test_harden_hooks_config_rewrites_to_absolute(tmp_path: Path) -> None:
    agents_dir = tmp_path / ".agents"
    hooks_dir = agents_dir / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "graph_context.py").write_text("# stub\n", encoding="utf-8")
    hooks_json = agents_dir / "hooks.json"
    hooks_json.write_text(
        json.dumps(
            {
                "buddhi-graph": {
                    "PreToolUse": [
                        {
                            "matcher": "read_file",
                            "hooks": [
                                {"type": "command", "command": "python hooks/graph_context.py"}
                            ],
                        }
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    _harden_hooks_config(agents_dir)
    data = json.loads(hooks_json.read_text(encoding="utf-8"))
    cmd = data["buddhi-graph"]["PreToolUse"][0]["hooks"][0]["command"]
    assert str(hooks_dir.resolve()) in cmd


def test_graph_context_pre_tool_use_logs_to_spool_and_duckdb(tmp_path: Path) -> None:
    if not is_duckdb_available():
        pytest.skip("duckdb extra not installed")

    repo = _create_repo(tmp_path / "repo")
    buddhi_home = tmp_path / "buddhi_home"
    installed_hook = _install_hook(repo)

    payload = {
        "hook_event_name": "PreToolUse",
        "tool_name": "read_file",
        "session_id": "sess-123",
        "tool_input": {"Path": str(repo / "src" / "app.py")},
    }
    env = {**os.environ, "BUDDHI_HOME": str(buddhi_home), "BUDDHI_METRICS": "1"}
    proc = subprocess.run(
        [sys.executable, str(installed_hook)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=str(tmp_path),
        env=env,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["decision"] == "allow"
    assert "src/app.py" in out["additionalContext"]
    assert "helper" in out["additionalContext"]

    spool = buddhi_home / "metrics-spool.jsonl"
    assert spool.is_file()
    store = MetricsStore(buddhi_home / "metrics.duckdb", spool_path=spool)
    assert store.flush_spool() == 1
    ov = store.query_overview(repo_id=compute_repo_id(repo))
    assert ov["hook_interceptions"] == 1


def test_graph_context_large_file_skeleton_and_post_grep(tmp_path: Path) -> None:
    repo = _create_repo(tmp_path / "repo_big")
    installed_hook = _install_hook(repo)
    env = {**os.environ, "BUDDHI_METRICS": "0"}

    # 1. PreToolUse on >300 line file without range -> skeleton & soft-redirect
    p1 = {
        "hook_event_name": "PreToolUse",
        "tool_name": "read_file",
        "session_id": "sess-streak-test",
        "tool_input": {"Path": str(repo / "src" / "big.py")},
    }
    r1 = subprocess.run(
        [sys.executable, str(installed_hook)],
        input=json.dumps(p1),
        text=True,
        capture_output=True,
        cwd=str(repo),
        env=env,
        check=True,
    )
    o1 = json.loads(r1.stdout)
    assert "Skeleton:" in o1["additionalContext"]
    assert "buddhi_get_context" in o1["additionalContext"]

    # 2. Second consecutive call (PostToolUse on grep) -> compact block + streak reminder
    p2 = {
        "hook_event_name": "PostToolUse",
        "tool_name": "grep",
        "session_id": "sess-streak-test",
        "tool_output": "src/app.py:1: def helper() -> int:",
    }
    r2 = subprocess.run(
        [sys.executable, str(installed_hook)],
        input=json.dumps(p2),
        text=True,
        capture_output=True,
        cwd=str(repo),
        env=env,
        check=True,
    )
    o2 = json.loads(r2.stdout)
    assert "[Buddhi Graph Context]" in o2["additionalContext"]
    assert "src/app.py" in o2["additionalContext"]
    assert "Tip:" in o2["additionalContext"]
