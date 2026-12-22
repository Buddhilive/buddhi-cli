"""Unit & integration tests for BuddhiAI CLI 2.0 migration remediation."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from buddhi.cli import app
from buddhi.core.db import CoreDatabase
from buddhi.core.embeddings import (
    EmbeddingGemma2Provider,
    HashTFIDFEmbeddingProvider,
    create_embedding_provider,
)
from buddhi.core.graph_sync import (
    remove_artifact_from_core,
    sync_capabilities_to_core,
    sync_single_artifact_to_core,
)
from buddhi.daemon.litert_adapter import (
    LiteRTError,
    LiteRTLMAdapter,
    MockLiteRTAdapter,
    _parse_litert_args,
)
from buddhi.daemon.protocol import JsonRpcRequest
from buddhi.daemon.session_manager import SessionManager
from buddhi.mcp.tools.artifacts import execute_manage_artifact
from buddhi.mcp.tools.attention import execute_attention_route


def _make_v1_core_db(db_path: Path) -> None:
    import sqlite_vec  # type: ignore[import-untyped]

    conn = sqlite3.connect(str(db_path))
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.executescript(
        """
        CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        CREATE TABLE graph_nodes (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('file', 'code_symbol', 'tool', 'skill', 'agent', 'workflow', 'memory_note')),
            name TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            payload_json TEXT NOT NULL DEFAULT '{}',
            owner_node_id TEXT REFERENCES graph_nodes(id) ON DELETE SET NULL,
            reliability_score REAL NOT NULL DEFAULT 1.0 CHECK (reliability_score >= 0.0 AND reliability_score <= 1.0),
            version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
            updated_at TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE node_embeddings USING vec0(
            node_id TEXT PRIMARY KEY,
            embedding FLOAT[768]
        );
        CREATE TABLE task_runs (
            id TEXT PRIMARY KEY,
            parent_source TEXT NOT NULL,
            goal TEXT NOT NULL,
            verify_cmd TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'passed', 'failed', 'escalated')),
            attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
            last_diff TEXT,
            last_error_summary TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );
        INSERT INTO schema_migrations VALUES (1, 'initial_core_schema', '2026-01-01T00:00:00+00:00');
        INSERT INTO graph_nodes VALUES ('skill:demo', 'skill', 'demo', 'Demo skill', '{}', NULL, 1.0, 1, '2026-01-01T00:00:00+00:00');
        INSERT INTO task_runs VALUES ('task:old', 'cli', 'old goal', 'pytest', 'passed', 1, 3, '', '', '2026-01-01T00:00:00+00:00', '2026-01-01T00:01:00+00:00');
        """
    )
    conn.commit()
    conn.close()


def test_db_migration_v1_to_v2_preserves_rows_and_allows_rule_and_goal_states(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / ".buddhi" / "core.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _make_v1_core_db(db_path)

    with CoreDatabase(tmp_path, embedding_dim=768) as db:
        versions = [
            int(r[0])
            for r in db.conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        ]
        assert versions == [1, 2]
        assert (
            db.conn.execute(
                "SELECT name FROM graph_nodes WHERE id = 'skill:demo'"
            ).fetchone()["name"]
            == "demo"
        )
        assert (
            db.conn.execute(
                "SELECT status FROM task_runs WHERE id = 'task:old'"
            ).fetchone()["status"]
            == "passed"
        )
        with db.transaction() as conn:
            conn.execute(
                "INSERT INTO graph_nodes VALUES ('rule:r1', 'rule', 'r1', 'Rule 1', '{}', NULL, 1.0, 1, '2026-12-21T00:00:00+00:00')"
            )
            conn.execute(
                "INSERT INTO task_runs VALUES ('task:p1', 'tui', 'paused goal', 'pytest', 'paused', 0, 3, NULL, NULL, '2026-12-21T00:00:00+00:00', NULL)"
            )
            conn.execute(
                "INSERT INTO task_runs VALUES ('task:c1', 'tui', 'cleared goal', 'pytest', 'cleared', 0, 3, NULL, NULL, '2026-12-21T00:00:00+00:00', '2026-12-21T00:01:00+00:00')"
            )

    # Reopening is idempotent.
    with CoreDatabase(tmp_path, embedding_dim=768) as db:
        assert (
            db.conn.execute(
                "SELECT COUNT(*) FROM graph_nodes WHERE kind = 'rule'"
            ).fetchone()[0]
            == 1
        )


def test_graph_sync_indexes_workflows_and_rules_and_single_artifact(
    tmp_path: Path,
) -> None:
    wf_dir = tmp_path / ".agents" / "workflows"
    rules_dir = tmp_path / ".agents" / "rules"
    wf_dir.mkdir(parents=True)
    rules_dir.mkdir(parents=True)
    wf_file = wf_dir / "deploy.md"
    wf_file.write_text(
        "---\nname: deploy\ndescription: Deploy workflow\n---\nRun deploy steps.\n",
        encoding="utf-8",
    )
    rule_file = rules_dir / "safety.md"
    rule_file.write_text(
        "---\nname: safety\ndescription: Safety rule\n---\nNever force push.\n",
        encoding="utf-8",
    )

    with CoreDatabase(tmp_path, embedding_dim=768) as db:
        stats = sync_capabilities_to_core(tmp_path, db, mcp_tools=[])
        assert stats.workflows_synced == 1
        assert stats.rules_synced == 1

        node_id = sync_single_artifact_to_core(
            tmp_path, db, "rule", "safety", rule_file, description="Updated safety rule"
        )
        assert node_id == "rule:safety"
        assert (
            db.conn.execute(
                "SELECT summary FROM graph_nodes WHERE id = 'rule:safety'"
            ).fetchone()["summary"]
            == "Updated safety rule"
        )

        remove_artifact_from_core(db, "rule", "safety")
        assert (
            db.conn.execute(
                "SELECT COUNT(*) FROM graph_nodes WHERE id = 'rule:safety'"
            ).fetchone()[0]
            == 0
        )


def test_manage_artifact_crud_and_security_guards(tmp_path: Path) -> None:
    # Create workflow, rule, skill, agent
    for kind, slug, body in (
        (
            "skill",
            "my-skill",
            "---\nname: my-skill\ndescription: Helpful skill\n---\nDo X.\n",
        ),
        ("workflow", "release-wf", "Run release checklist."),
        ("rule", "strict-types", "Always type public functions."),
        ("agent", "qa-bot", "Reviews test coverage."),
    ):
        res = json.loads(
            execute_manage_artifact(
                kind, "add", name=slug, content=body, root_path=tmp_path
            )
        )
        assert res["status"] == "ok", res
        assert res["core_synced"] is True
        assert (tmp_path / res["path"]).is_file()

    # Discoverable immediately via Phase 1 attention route
    hits = json.loads(
        execute_attention_route(
            "strict-types public functions", kind="rule", top_k=3, root_path=tmp_path
        )
    )
    assert any(h["id"] == "rule:strict-types" for h in hits)

    # List & update & remove
    listed = json.loads(execute_manage_artifact("rule", "list", root_path=tmp_path))
    assert [i["name"] for i in listed["items"]] == ["strict-types"]

    updated = json.loads(
        execute_manage_artifact(
            "rule",
            "update",
            name="strict-types",
            content="Always type every function and method.",
            root_path=tmp_path,
        )
    )
    assert updated["status"] == "ok"

    removed = json.loads(
        execute_manage_artifact(
            "rule", "remove", name="strict-types", root_path=tmp_path
        )
    )
    assert removed["status"] == "ok"
    assert not (tmp_path / ".agents" / "rules" / "strict-types.md").exists()

    # Security rejections: traversal, Windows reserved, secrets
    for bad_name in ("../escape", "con", "UPPERCASE"):
        err = json.loads(
            execute_manage_artifact(
                "rule", "add", name=bad_name, content="ok", root_path=tmp_path
            )
        )
        assert err["status"] == "error"

    secret_err = json.loads(
        execute_manage_artifact(
            "rule",
            "add",
            name="leak-check",
            content="api_key = sk-1234567890abcdef1234567890abcdef12345678",
            root_path=tmp_path,
        )
    )
    assert secret_err["status"] == "error"


def test_litert_args_parsing_and_embedding_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _parse_litert_args("", "/m.litert") == ["--model", "/m.litert"]
    assert _parse_litert_args("run {model} --backend=cpu", "/m.litert") == [
        "run",
        "/m.litert",
        "--backend=cpu",
    ]
    with pytest.raises(LiteRTError):
        _parse_litert_args("run {model} && rm -rf /", "/m.litert")

    adapter = LiteRTLMAdapter(bin_path="nonexistent-litert-bin-xyz")
    ok, msg = adapter.probe_version()
    assert not ok
    assert "not found" in msg

    monkeypatch.setenv("BUDDHI_EMBEDDING_BACKEND", "hash")
    assert isinstance(
        create_embedding_provider(dimension=768), HashTFIDFEmbeddingProvider
    )
    monkeypatch.setenv("BUDDHI_EMBEDDING_BACKEND", "gemma2")
    assert isinstance(create_embedding_provider(dimension=768), EmbeddingGemma2Provider)
    with pytest.raises(ValueError, match="Unsupported BUDDHI_EMBEDDING_BACKEND"):
        create_embedding_provider(backend="cloud-openai", dimension=768)


def test_daemon_event_replay_and_goal_control_rpcs(tmp_path: Path) -> None:
    async def _run() -> None:
        mgr = SessionManager(tmp_path, adapter=MockLiteRTAdapter())
        try:
            mgr.broadcast_notification(
                "task.stream",
                {
                    "task_id": "t1",
                    "phase": "context",
                    "token_usage": 100,
                    "log_line": "one",
                },
            )
            mgr.broadcast_notification(
                "task.stream",
                {
                    "task_id": "t1",
                    "phase": "reason",
                    "token_usage": 200,
                    "log_line": "two",
                },
            )
            mgr.broadcast_notification(
                "task.stream",
                {
                    "task_id": "t1",
                    "phase": "verify",
                    "token_usage": 250,
                    "log_line": "three",
                },
            )

            replay = await mgr.handle_request(
                JsonRpcRequest(
                    id=1, method="event/replay", params={"since_seq": 1, "limit": 10}
                )
            )
            assert replay.error is None
            assert len(replay.result["events"]) == 2
            assert replay.result["events"][0]["seq"] == 2
            assert replay.result["latest_seq"] == 3

            # Checks two-step flow
            added = await mgr.handle_request(
                JsonRpcRequest(
                    id=2,
                    method="goal.checks",
                    params={"action": "add", "cmd": "pytest -q"},
                )
            )
            assert added.result["proposed_checks"] == ["pytest -q"]
            confirmed = await mgr.handle_request(
                JsonRpcRequest(id=3, method="goal.checks", params={"action": "confirm"})
            )
            assert confirmed.result["checks"] == ["pytest -q"]
            assert confirmed.result["proposed_checks"] == []

            # Pause / resume / status / clear
            paused = await mgr.handle_request(
                JsonRpcRequest(id=4, method="goal.pause", params={})
            )
            assert paused.result["status"] == "paused"
            status = await mgr.handle_request(
                JsonRpcRequest(id=5, method="goal.status", params={})
            )
            assert status.result["paused"] is True
            resumed = await mgr.handle_request(
                JsonRpcRequest(id=6, method="goal.resume", params={})
            )
            assert resumed.result["status"] == "running"
            cleared = await mgr.handle_request(
                JsonRpcRequest(id=7, method="goal.clear", params={})
            )
            assert cleared.result["status"] == "cleared"
        finally:
            await mgr.close()

    asyncio.run(_run())


def test_exec_detach_and_tui_goal_command_grammar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spawned: list[list[str]] = []

    def _fake_popen(cmd: list[str], **_kwargs: object) -> object:
        spawned.append(cmd)
        return object()

    monkeypatch.setattr("buddhi.commands.exec_cmd.subprocess.Popen", _fake_popen)
    runner = CliRunner()
    res = runner.invoke(
        app,
        [
            "exec",
            "--goal",
            "fix bug",
            "--verify",
            "pytest",
            "--detach",
            "--workspace",
            str(tmp_path),
        ],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout.strip())
    assert payload["detached"] is True
    assert payload["status"] == "running"
    assert len(spawned) == 1

    bad = runner.invoke(
        app,
        ["exec", "--goal", "x", "--verify", "pytest", "--transcript", "invalid"],
    )
    assert bad.exit_code == 1


def test_tui_goal_command_grammar() -> None:
    pytest.importorskip("textual")
    from buddhi.tui.app import parse_goal_command

    assert parse_goal_command("/goal status") == ("goal.status", {})
    assert parse_goal_command("/goal pause") == ("goal.pause", {})
    assert parse_goal_command("/goal resume") == ("goal.resume", {})
    assert parse_goal_command("/goal reopen task:123") == (
        "goal.reopen",
        {"task_id": "task:123"},
    )
    assert parse_goal_command("/goal clear") == ("goal.clear", {})
    assert parse_goal_command("/goal checks add pytest -q") == (
        "goal.checks",
        {"action": "add", "cmd": "pytest -q"},
    )
    assert parse_goal_command("/goal checks confirm") == (
        "goal.checks",
        {"action": "confirm"},
    )
    method, params = parse_goal_command('/goal Fix bug --verify "pytest" --files a.py')
    assert method == "task.submit"
    assert params["goal"] == "Fix bug"
    assert params["target_files"] == ["a.py"]
