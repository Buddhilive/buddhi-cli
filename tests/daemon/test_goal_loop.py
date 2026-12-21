"""Unit tests for ``buddhi.daemon.goal_loop`` (US1 / SC-002)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from conftest import make_py_verify_cmd, requires_sqlite_vec

from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
from buddhi.core.memory_engine import MemoryEngine
from buddhi.daemon.goal_loop import GoalRunner, PatchValidator
from buddhi.daemon.litert_adapter import MockLiteRTAdapter


def _patch_json(path: str, search: str, replace: str) -> str:
    return json.dumps(
        {
            "patches": [
                {"path": path, "search": search, "replace": replace},
            ]
        }
    )


def test_patch_validator_blocks_escape_and_undeclared(tmp_git_workspace: Path) -> None:
    validator = PatchValidator(tmp_git_workspace, ["target.py"])

    with pytest.raises(ValueError, match="target_files|escape|traversal"):
        validator.validate_path("../outside.py")

    with pytest.raises(ValueError, match="target_files|allowed"):
        validator.validate_path("other.py")

    with pytest.raises(ValueError, match="(?i)absolute|drive|target_files"):
        validator.validate_path(str((tmp_git_workspace / "target.py").resolve()))


@requires_sqlite_vec
def test_goal_runner_passes_on_attempt_1_and_records_memory(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    mem = MemoryEngine(daemon_core_db, HashTFIDFEmbeddingProvider(dimension=768))
    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 42")]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; assert 'VALUE = 42' in Path('target.py').read_text(encoding='utf-8')"
    )
    events: list[dict[str, Any]] = []

    async def on_event(ev: dict[str, Any]) -> None:
        events.append(ev)

    runner = GoalRunner(
        db=daemon_core_db,
        workspace=tmp_git_workspace,
        adapter=adapter,
        memory_engine=mem,
    )
    result = asyncio.run(
        runner.run(
            goal="Update VALUE to 42",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            on_event=on_event,
        )
    )

    assert result.status == "passed"
    assert result.attempts == 1
    assert "VALUE = 42" in result.diff_summary

    row = daemon_core_db.conn.execute(
        "SELECT status, attempts, last_diff FROM task_runs WHERE id = ?",
        (result.task_id,),
    ).fetchone()
    assert row is not None
    assert row["status"] == "passed"
    assert int(row["attempts"]) == 1
    assert "VALUE = 42" in str(row["last_diff"])

    phases = [e["params"]["phase"] for e in events if e.get("method") == "task.stream"]
    for expected in ("context", "reason", "tool", "verify"):
        assert expected in phases

    notes = mem.recall("Update VALUE to 42", top_k=5)
    assert any(n.metadata.get("source_type") == "verification" for n in notes)


@requires_sqlite_vec
def test_goal_runner_retries_and_passes_on_attempt_2(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[
            _patch_json("target.py", "VALUE = 1", "VALUE = 2"),
            _patch_json("target.py", "VALUE = 2", "VALUE = 99"),
        ]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; import sys; "
        "txt = Path('target.py').read_text(encoding='utf-8'); "
        "print('noise\\n' * 80); "
        "sys.exit(0 if 'VALUE = 99' in txt else 1)"
    )

    runner = GoalRunner(db=daemon_core_db, workspace=tmp_git_workspace, adapter=adapter)
    result = asyncio.run(
        runner.run(
            goal="Update VALUE to 99",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            max_attempts=3,
        )
    )

    assert result.status == "passed"
    assert result.attempts == 2
    assert len(adapter.calls) == 2
    assert adapter.calls[1].total_tokens <= 8000


@requires_sqlite_vec
def test_goal_runner_escalates_and_preserves_edits(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[
            _patch_json("target.py", "VALUE = 1", "VALUE = 2"),
            _patch_json("target.py", "VALUE = 2", "VALUE = 3"),
            _patch_json("target.py", "VALUE = 3", "VALUE = 4"),
        ]
    )
    verify_cmd = make_py_verify_cmd(
        "import sys; print('err_line_secret_api_key=sk-proj-' + 'a'*40); "
        "print('x' * 5000); sys.exit(1)"
    )

    runner = GoalRunner(db=daemon_core_db, workspace=tmp_git_workspace, adapter=adapter)
    result = asyncio.run(
        runner.run(
            goal="Impossible goal",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            max_attempts=3,
        )
    )

    assert result.status == "escalated"
    assert result.attempts == 3
    assert len(result.verification_output) <= 2000
    assert "sk-proj-" not in result.verification_output
    assert "VALUE = 4" in (tmp_git_workspace / "target.py").read_text(encoding="utf-8")


@requires_sqlite_vec
def test_goal_runner_rejects_unmatched_search_without_corrupting_file(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "DOES_NOT_EXIST", "VALUE = 7")]
    )
    verify_cmd = make_py_verify_cmd("import sys; sys.exit(0)")

    runner = GoalRunner(db=daemon_core_db, workspace=tmp_git_workspace, adapter=adapter)
    result = asyncio.run(
        runner.run(
            goal="Bad patch",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            max_attempts=1,
        )
    )

    assert result.status == "escalated"
    assert (tmp_git_workspace / "target.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 1\n"


@requires_sqlite_vec
def test_goal_runner_handles_verify_timeout(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 2")]
    )
    verify_cmd = make_py_verify_cmd("import time; time.sleep(5)")

    runner = GoalRunner(
        db=daemon_core_db,
        workspace=tmp_git_workspace,
        adapter=adapter,
        verify_timeout=0.3,
    )
    result = asyncio.run(
        runner.run(
            goal="Timeout test",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            max_attempts=1,
        )
    )

    assert result.status == "escalated"
    assert "timed out" in result.verification_output.lower()


@requires_sqlite_vec
def test_goal_runner_context_phase_enriches_prompt_with_graph_and_memory_within_8k(
    tmp_git_workspace: Path, daemon_core_db: Any
) -> None:
    from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
    from buddhi.core.memory_engine import MemoryEngine
    from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore

    provider = HashTFIDFEmbeddingProvider(dimension=768)
    vector_store = ToolVectorStore(daemon_core_db, provider)
    schema_loader = LazySchemaLoader(daemon_core_db)
    memory_engine = MemoryEngine(daemon_core_db, provider)

    with daemon_core_db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO graph_nodes (id, kind, name, summary, payload_json, updated_at)
            VALUES (?, 'tool', ?, ?, ?, '2026-12-21T00:00:00Z')
            """,
            (
                "tool:search_code",
                "search_code",
                "Search code graph symbols for target edits",
                json.dumps({"name": "search_code", "parameters": {"query": "string"}}),
            ),
        )
    vector_store.upsert_node_embedding(
        "tool:search_code", "search_code Search code graph symbols for target edits"
    )
    memory_engine.create_note(
        "Use strict WAL mode for concurrent SQLite access",
        source_type="decision",
        context_description="SQLite target edits",
        keywords=["sqlite", "wal", "target"],
        tags=["db"],
    )

    adapter = MockLiteRTAdapter(
        responses=[_patch_json("target.py", "VALUE = 1", "VALUE = 99")]
    )
    verify_cmd = make_py_verify_cmd(
        "from pathlib import Path; assert 'VALUE = 99' in Path('target.py').read_text(encoding='utf-8')"
    )
    runner = GoalRunner(
        db=daemon_core_db,
        workspace=tmp_git_workspace,
        adapter=adapter,
        memory_engine=memory_engine,
        vector_store=vector_store,
        schema_loader=schema_loader,
    )
    result = asyncio.run(
        runner.run(
            goal="Update target.py for sqlite wal search_code",
            verify_cmd=verify_cmd,
            target_files=["target.py"],
            max_attempts=1,
        )
    )

    assert result.status == "passed"
    assert len(adapter.calls) == 1
    window = adapter.calls[0]
    rendered = "\n".join(m.content for m in window.messages)
    assert window.total_tokens <= 8000
    assert "search_code" in rendered
    assert "Use strict WAL mode" in rendered
