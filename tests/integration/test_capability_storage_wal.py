"""Integration tests for SQLite WAL concurrency, DB-backed CRUD/versioning, precedence, and CLI."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from typer.testing import CliRunner

from buddhi.capabilities.models import DbCapabilityInput, RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.cli.app import app
from buddhi.storage.db import DatabaseManager


def test_db_backed_crud_versioning_and_precedence(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    try:
        v1 = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="return-policy",
                summary_tier1="Company return policy v1",
                payload_tier2="30-day returns.",
            )
        )
        assert v1.version == 1
        sub = svc.retrieve(RetrievalQuery(intent="return policy"))
        assert any(n.id == v1.id for n in sub.nodes)

        v2 = svc.upsert_db_capability(
            DbCapabilityInput(
                kind="skill",
                name="return-policy",
                summary_tier1="Company return policy v2",
                payload_tier2="60-day returns with receipt.",
            )
        )
        assert v2.version == 2
        assert v2.version_hash != v1.version_hash

        # Disable removes from retrieval
        disabled = svc.set_enabled(v2.id, False)
        assert disabled is not None and disabled.enabled is False
        sub2 = svc.retrieve(RetrievalQuery(intent="return policy"))
        assert not any(n.id == v2.id for n in sub2.nodes)
    finally:
        db.close()


def test_wal_concurrent_writers_no_sqlite_busy(isolated_env: dict[str, Path]) -> None:
    ws = isolated_env["workspace"]
    db = DatabaseManager(isolated_env["buddhi_home"] / "buddhi.db")
    db.initialize()
    svc = CapabilityGraphService(db, ws)
    errors: list[Exception] = []

    def worker(idx: int) -> None:
        try:
            for j in range(10):
                svc.upsert_db_capability(
                    DbCapabilityInput(
                        kind="skill",
                        name=f"conc-{idx}-{j}",
                        summary_tier1=f"Concurrent skill {idx} {j}",
                    )
                )
        except Exception as exc:
            errors.append(exc)

    try:
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert errors == []
    finally:
        db.close()


def test_cli_capability_commands(isolated_env: dict[str, Path], monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ws = isolated_env["workspace"]
    monkeypatch.chdir(ws)
    runner = CliRunner()

    res_add = runner.invoke(
        app,
        [
            "capability",
            "add",
            "skill",
            "cli-demo",
            "--summary",
            "CLI backed dynamic skill",
            "--payload",
            "Follow these CLI steps.",
        ],
    )
    assert res_add.exit_code == 0, res_add.output
    created = json.loads(res_add.output)
    cid = created["id"]

    res_list = runner.invoke(app, ["capability", "list"])
    assert res_list.exit_code == 0
    assert cid in res_list.output

    res_explain = runner.invoke(app, ["capability", "explain-retrieval", "cli dynamic skill"])
    assert res_explain.exit_code == 0
    assert "cli-demo" in res_explain.output

    res_disable = runner.invoke(app, ["capability", "disable", cid])
    assert res_disable.exit_code == 0
    assert json.loads(res_disable.output)["enabled"] is False
