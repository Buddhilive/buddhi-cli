"""Integration tests for SQLite WAL persistence, event replay, and item.delta exclusion."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddhi.storage.db import DatabaseManager, spill_large_output
from buddhi.storage.repositories import Repositories


def test_sqlite_wal_and_crud_durability(isolated_env: dict[str, Path]) -> None:
    db_path = isolated_env["buddhi_home"] / "buddhi.db"
    db = DatabaseManager(db_path)
    db.initialize()
    try:
        with db.read_conn() as conn:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert str(mode).lower() == "wal"

        repos = Repositories(db)
        proj = repos.upsert_project(str(isolated_env["workspace"]))
        thread = repos.create_thread(project_id=proj.id, title="Hello")
        turn = repos.create_turn(thread.id, "Say hi")
        repos.append_turn_item(turn.id, thread.id, "user_message", "Say hi")
        repos.complete_turn(turn.id, status="passed", final_text="Hi!", output_tokens=5)

        evt1 = repos.append_event("thread.updated", {"thread_id": thread.id}, thread_id=thread.id)
        evt2 = repos.append_event("task.stream", {"phase": "verify"}, thread_id=thread.id)
        assert evt2.seq > evt1.seq

        with pytest.raises(ValueError, match="live-only"):
            repos.append_event("item.delta", {"text": "chunk"})

        replay = repos.replay_events(after_seq=evt1.seq)
        assert len(replay["events"]) == 1
        assert replay["events"][0]["method"] == "task.stream"
        assert replay["gap_detected"] is False
    finally:
        db.close()


def test_large_output_spills_to_artifacts(isolated_env: dict[str, Path]) -> None:
    big = "x" * (70 * 1024)
    inline, spill = spill_large_output(isolated_env["buddhi_home"] / "artifacts", big, "term")
    assert len(inline.encode("utf-8")) == 64 * 1024
    assert spill is not None
    assert (isolated_env["buddhi_home"] / "artifacts" / spill).exists()
