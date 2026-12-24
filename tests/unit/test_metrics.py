"""Unit tests for the DuckDB invocation metrics store, CLI, and TUI."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from buddhi.cli.app import _extract_cli_command, app
from buddhi.metrics.models import MetricEvent, is_duckdb_available
from buddhi.metrics.store import MetricsStore, build_invocation, record_event

runner = CliRunner()


def test_extract_cli_command_tracks_operational_and_skips_metrics() -> None:
    assert _extract_cli_command(["init"]) == ("init", None)
    assert _extract_cli_command(["generate"]) == ("generate", None)
    assert _extract_cli_command(["doctor"]) == ("doctor", None)
    assert _extract_cli_command(["mcp", "--root", "."]) == ("mcp", None)
    assert _extract_cli_command(["tui"]) == ("tui", None)
    assert _extract_cli_command(["capabilities", "search", "auth"]) == (
        "capabilities",
        "search",
    )
    assert _extract_cli_command(["capabilities", "list"]) == ("capabilities", "list")
    # Excluded
    assert _extract_cli_command([]) == (None, None)
    assert _extract_cli_command(["--version"]) == (None, None)
    assert _extract_cli_command(["-V"]) == (None, None)
    assert _extract_cli_command(["init", "--help"]) == (None, None)
    assert _extract_cli_command(["metrics"]) == (None, None)
    assert _extract_cli_command(["metrics", "status"]) == (None, None)
    assert _extract_cli_command(["metrics", "prune", "--days", "7"]) == (None, None)


def test_record_event_opt_out_and_missing_duckdb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = tmp_path / "metrics.duckdb"
    monkeypatch.setenv("BUDDHI_METRICS", "0")
    assert (
        record_event(source="cli", tool_or_cmd="init", metrics_db=db) == "disabled"
    )
    assert not db.exists()

    monkeypatch.setenv("BUDDHI_METRICS", "1")
    with patch("buddhi.metrics.store.is_duckdb_available", return_value=False):
        assert (
            record_event(source="mcp", tool_or_cmd="buddhi_graph", metrics_db=db)
            == "disabled"
        )


def test_metrics_status_without_duckdb(tmp_path: Path) -> None:
    db = tmp_path / "metrics.duckdb"
    with patch("buddhi.cli.cmd_metrics.is_duckdb_available", return_value=False):
        res = runner.invoke(app, ["metrics", "--metrics-db", str(db), "--json"])
        assert res.exit_code == 1
        data = json.loads(res.stdout)
        assert data["duckdb_available"] is False


def test_spool_fallback_and_flush_ingest(tmp_path: Path) -> None:
    pytest.importorskip("duckdb")
    db = tmp_path / "metrics.duckdb"
    spool = tmp_path / "metrics-spool.jsonl"
    store = MetricsStore(db, spool_path=spool, max_retries=1)

    ev1 = MetricEvent(
        source="mcp",
        tool_or_cmd="buddhi_discover_capabilities",
        session_id="sess1",
        repo_id="abc123def456",
        phase="plan",
        query_text="refactor auth middleware",
        result_count=2,
        gated_count=1,
        est_tokens=180,
        duration_ms=12.5,
    )
    ev1.invocations = [
        build_invocation(ev1.event_id, "global:skill:auth", "matched", rank=1, score=0.025),
        build_invocation(ev1.event_id, "global:rule:verify", "gated"),
    ]

    with patch.object(
        store,
        "_connect_with_retry",
        side_effect=OSError("IO Error: Could not set lock on file metrics.duckdb"),
    ):
        assert store.record(ev1) == "spooled"
    assert spool.is_file()
    assert store.status()["spool_pending"] == 0  # status() flushes spool into DuckDB
    assert not spool.exists()

    overview = store.query_overview()
    assert overview["total_events"] == 1
    assert overview["mcp_events"] == 1
    assert overview["total_gated"] == 1
    assert overview["unique_capabilities"] == 2

    caps = store.query_top_capabilities()
    assert len(caps) == 2
    by_id = {c["capability_id"]: c for c in caps}
    assert by_id["global:skill:auth"]["matched"] == 1
    assert by_id["global:rule:verify"]["gated"] == 1


def test_queries_prune_export_and_cli(tmp_path: Path) -> None:
    pytest.importorskip("duckdb")
    db = tmp_path / "metrics.duckdb"
    store = MetricsStore(db)

    old_ts = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
    old_ev = MetricEvent(
        source="cli",
        tool_or_cmd="doctor",
        session_id="cli1",
        repo_id="repo00000001",
        duration_ms=40.0,
        ts=old_ts,
    )
    recent_ev = MetricEvent(
        source="mcp",
        tool_or_cmd="buddhi_discover_capabilities",
        session_id="mcp1",
        repo_id="repo00000001",
        phase="build",
        query_text="fix failing pytest",
        result_count=3,
        gated_count=1,
        est_tokens=220,
        duration_ms=18.2,
    )
    recent_ev.invocations = [
        build_invocation(
            recent_ev.event_id, "global:skill:pytest", "matched", rank=1, score=0.03
        ),
        build_invocation(recent_ev.event_id, "global:skill:pytest", "loaded", rank=1),
    ]
    assert store.record(old_ev) == "written"
    assert store.record(recent_ev) == "written"

    assert store.list_repos() == ["repo00000001"]
    assert len(store.query_queries(days=30)) == 1
    assert store.query_queries(days=30)[0]["hit_rate"] == 100.0
    assert len(store.query_tools_cli(days=30)) == 1

    detail = store.get_event_detail(recent_ev.event_id)
    assert detail is not None
    assert len(detail["invocations"]) == 2

    # Export CSV & JSON
    csv_text = store.export_events(fmt="csv")
    assert "buddhi_discover_capabilities" in csv_text
    assert "doctor" in csv_text

    res_json = runner.invoke(
        app, ["metrics", "--metrics-db", str(db), "--days", "30", "--json"]
    )
    assert res_json.exit_code == 0
    payload = json.loads(res_json.stdout)
    assert payload["overview"]["total_events"] == 1

    res_prune = runner.invoke(
        app, ["metrics", "prune", "--days", "30", "--metrics-db", str(db)]
    )
    assert res_prune.exit_code == 0
    assert store.query_overview(days=None)["total_events"] == 1


@pytest.mark.asyncio
async def test_metrics_tui_smoke(tmp_path: Path) -> None:
    pytest.importorskip("duckdb")
    pytest.importorskip("textual")
    from buddhi.cli.tui_metrics import MetricsDashboardApp

    db = tmp_path / "metrics.duckdb"
    store = MetricsStore(db)
    ev = MetricEvent(
        source="mcp",
        tool_or_cmd="buddhi_discover_capabilities",
        session_id="s1",
        repo_id="r1",
        query_text="smoke test query",
        result_count=1,
        duration_ms=5.0,
    )
    ev.invocations = [
        build_invocation(ev.event_id, "global:skill:smoke", "matched", rank=1, score=0.5)
    ]
    store.record(ev)

    tui = MetricsDashboardApp(store=store, initial_days=30)
    async with tui.run_test() as pilot:
        await pilot.pause()
        assert tui.query_one("#tabs").active == "tab-overview"
        await pilot.press("2")
        assert tui.query_one("#tabs").active == "tab-caps"
        await pilot.press("3")
        assert tui.query_one("#tabs").active == "tab-queries"
        await pilot.press("4")
        assert tui.query_one("#tabs").active == "tab-tools"
        await pilot.press("5")
        assert tui.query_one("#tabs").active == "tab-events"
        assert is_duckdb_available() is True
