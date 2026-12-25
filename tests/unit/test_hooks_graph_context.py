"""Tests for hardened Antigravity hooks.json and graph_context.py metrics spooling."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from buddhi.cli.cmd_doctor import _extract_hook_scripts
from buddhi.cli.cmd_init import _harden_hooks_config
from buddhi.codegraph.builder import build_code_graph
from buddhi.core.paths import code_graph_db_path, compute_repo_id
from buddhi.metrics import MetricEvent, MetricsStore, is_duckdb_available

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
    build_code_graph(
        root,
        db_path=code_graph_db_path(root),
        include_git_history=False,
        register=False,
    )
    return root


def test_harden_hooks_config_rewrites_to_absolute_and_doctor_verifies(tmp_path: Path) -> None:
    agents_dir = tmp_path / ".agents"
    hooks_dir = agents_dir / "hooks"
    hooks_dir.mkdir(parents=True)
    (hooks_dir / "graph_context.py").write_text("# stub\n", encoding="utf-8")
    (hooks_dir / "guard_destructive.py").write_text("# stub\n", encoding="utf-8")

    hooks_json = agents_dir / "hooks.json"
    hooks_json.write_text(
        json.dumps(
            {
                "hooks": {
                    "PreToolUse": [
                        {
                            "matcher": "*",
                            "hooks": [
                                {"type": "command", "command": "python hooks/graph_context.py"},
                                {"type": "command", "command": "python hooks/guard_destructive.py"},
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
    cmds = [h["command"] for h in data["hooks"]["PreToolUse"][0]["hooks"]]
    assert len(cmds) == 2
    for cmd in cmds:
        assert str(hooks_dir.resolve()) in cmd

    scripts = _extract_hook_scripts(data)
    assert len(scripts) == 2
    assert all(Path(s).is_absolute() and Path(s).is_file() for s in scripts)


def test_graph_context_pre_tool_use_logs_to_spool_and_duckdb(tmp_path: Path) -> None:
    if not is_duckdb_available():
        pytest.skip("duckdb extra not installed")

    repo = _create_repo(tmp_path / "repo")
    buddhi_home = tmp_path / "buddhi_home"
    # Install copy under <repo>/.agents/hooks/graph_context.py so repo discovery works from any cwd
    installed_hook = repo / ".agents" / "hooks" / "graph_context.py"
    installed_hook.parent.mkdir(parents=True, exist_ok=True)
    installed_hook.write_text(HOOK_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")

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
        cwd=str(tmp_path),  # intentionally NOT repo root
        env=env,
        check=True,
    )
    out = json.loads(proc.stdout)
    assert out["decision"] == "allow"
    assert "src/app.py" in out["additionalContext"]
    assert "helper" in out["additionalContext"]

    spool = buddhi_home / "metrics-spool.jsonl"
    assert spool.is_file()
    lines = [ln for ln in spool.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    ev_dict = json.loads(lines[0])
    assert ev_dict["source"] == "hook"
    assert ev_dict["tool_or_cmd"] == "graph_context"
    assert ev_dict["action"] == "pre_tool_use"
    assert ev_dict["repo_id"] == compute_repo_id(repo)
    assert ev_dict["result_count"] >= 2
    assert ev_dict["est_tokens"] > 0

    # Verify MetricsStore flushes the spool into DuckDB on next write
    store = MetricsStore(buddhi_home / "metrics.duckdb", spool_path=spool)
    store.record(
        MetricEvent(source="mcp", tool_or_cmd="buddhi_graph", session_id="s1", repo_id="other")
    )
    tools = {
        (row["source"], row["tool_or_cmd"], row["action"]): row
        for row in store.query_tools_cli(days=None)
    }
    assert ("hook", "graph_context", "pre_tool_use") in tools
    assert tools[("hook", "graph_context", "pre_tool_use")]["total_tokens"] > 0


def test_graph_context_session_start_logs_staleness(tmp_path: Path) -> None:
    repo = _create_repo(tmp_path / "repo")
    (repo / ".git").mkdir()
    (repo / ".git" / "HEAD").write_text("deadbeef" * 5 + "\n", encoding="utf-8")
    # Write a fake built_at_commit in meta so staleness triggers
    import sqlite3

    with sqlite3.connect(code_graph_db_path(repo)) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('built_at_commit', ?)",
            ("cafebabe" * 5,),
        )
        conn.commit()

    buddhi_home = tmp_path / "buddhi_home"
    installed_hook = repo / ".agents" / "hooks" / "graph_context.py"
    installed_hook.parent.mkdir(parents=True, exist_ok=True)
    installed_hook.write_text(HOOK_SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")

    payload = {"hook_event_name": "SessionStart", "session_id": "sess-start-1"}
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
    assert "built at commit cafebabe" in out["additionalContext"]

    spool = buddhi_home / "metrics-spool.jsonl"
    ev_dict = json.loads(spool.read_text(encoding="utf-8").strip())
    assert ev_dict["action"] == "session_start"
    assert ev_dict["result_count"] == 1
    assert ev_dict["est_tokens"] > 0
