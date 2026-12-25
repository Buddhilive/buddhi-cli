"""Tests for buddhi.tokenwise filtering, repeat-read, Gemma fallback, evolution, and CLI."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from buddhi.cli.app import app
from buddhi.tokenwise.engine import handle_post_tool_use, handle_stop_hook
from buddhi.tokenwise.evolve import disable_rule, evolve_rules, list_rules, rollback_rule
from buddhi.tokenwise.filters import apply_deterministic_filter, extract_command_sig
from buddhi.tokenwise.gemma import GemmaConfig, summarize_with_gemma
from buddhi.tokenwise.report import build_report_data, render_report_text
from buddhi.tokenwise.store import TokenWiseStore
from buddhi.tokenwise.tokens import count_tokens


def test_extract_command_sig() -> None:
    assert extract_command_sig("uv run pytest -v tests/") == "uv run pytest"
    assert extract_command_sig("git status -s") == "git status"
    assert extract_command_sig("git diff HEAD~1 | head -n 50") == "git diff"
    assert extract_command_sig("ruff check src") == "ruff"


def test_deterministic_pytest_filter_preserves_failure() -> None:
    lines = ["=== test session starts ===", "collected 80 items"]
    for i in range(79):
        lines.append(f"tests/test_a.py::test_ok_{i} PASSED")
    lines.extend(
        [
            "tests/test_a.py::test_boom FAILED",
            "=== FAILURES ===",
            "AssertionError: expected 1 == 2",
            "=== 1 failed, 79 passed in 1.2s ===",
        ]
    )
    raw = "\n".join(lines)
    res = apply_deterministic_filter(raw, "uv run pytest")
    assert res.filter_name == "test-runner"
    assert "AssertionError: expected 1 == 2" in res.text
    assert "test_boom FAILED" in res.text
    assert count_tokens(res.text) < count_tokens(raw)


def test_deterministic_ansi_and_progress_cleanup() -> None:
    raw = (
        "\x1b[32mDownloading\x1b[0m 10% [==]\rDownloading 100% [====]\n"
        + ("ok line\n" * 40)
        + "ERROR: disk full\n"
    )
    res = apply_deterministic_filter(raw, "custom-tool")
    assert "\x1b[" not in res.text
    assert "ERROR: disk full" in res.text


def test_post_tool_use_trims_and_records_metrics(tmp_path: Path) -> None:
    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    raw = "\n".join([f"tests/t.py::test_{i} PASSED" for i in range(120)]) + (
        "\nFAILED tests/t.py::test_bad\n=== 1 failed, 120 passed ===\n"
    )
    resp = handle_post_tool_use(
        {
            "hookEventName": "PostToolUse",
            "conversationId": "conv-1",
            "stepIdx": 3,
            "toolCall": {"name": "run_command", "args": {"CommandLine": "uv run pytest"}},
            "result": raw,
            "error": "",
        },
        repo_root=tmp_path,
        store=store,
    )
    assert "overwriteResult" in resp
    out = resp["overwriteResult"]
    assert "[tokenwise: -" in out
    assert "recall " in out
    assert "FAILED tests/t.py::test_bad" in out

    report = build_report_data(store)
    assert report["events"] == 1
    assert report["total_saved_tokens"] > 0
    assert report["engines"]["deterministic"]["events"] == 1
    assert "TokenWise Savings Report" in render_report_text(report)


def test_repeat_read_deduplicates_once_then_returns_full(tmp_path: Path) -> None:
    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    content = "\n".join([f"line {i}: some code here in module" for i in range(80)])
    payload = {
        "hookEventName": "PostToolUse",
        "conversationId": "conv-rr",
        "stepIdx": 1,
        "toolCall": {"name": "read_file", "args": {"Path": "src/a.py", "StartLine": 1}},
        "result": content,
    }
    first = handle_post_tool_use(payload, repo_root=tmp_path, store=store)
    assert first == {}

    second = handle_post_tool_use({**payload, "stepIdx": 5}, repo_root=tmp_path, store=store)
    assert "overwriteResult" in second
    assert "unchanged since step 1" in second["overwriteResult"]

    # Third read immediately after a note returns full text again
    third = handle_post_tool_use({**payload, "stepIdx": 7}, repo_root=tmp_path, store=store)
    assert third == {}


def test_gemma_summarizer_validation_and_fallback() -> None:
    cfg = GemmaConfig(
        enabled=True,
        base_url="http://127.0.0.1:9999",
        model="gemma4-e2b",
        timeout=1.0,
        min_raw_tokens=10,
        min_det_tokens=5,
    )
    text = "line\n" * 100 + "ERROR: boom\n"
    det_tok = count_tokens(text)

    # Unreachable falls back cleanly
    out, reason = summarize_with_gemma(text, command="cmd", det_tokens=det_tok, cfg=cfg)
    assert out is None and reason is not None

    # Mocked output dropping errors is rejected
    with patch(
        "buddhi.tokenwise.gemma._chat_completion",
        return_value=("All fine", None),
    ):
        out, reason = summarize_with_gemma(text, command="cmd", det_tokens=det_tok, cfg=cfg)
        assert out is None and reason == "dropped_errors"

    # Mocked shorter output preserving errors is accepted
    with patch(
        "buddhi.tokenwise.gemma._chat_completion",
        return_value=("Summary: ERROR: boom", None),
    ):
        out, reason = summarize_with_gemma(text, command="cmd", det_tokens=det_tok, cfg=cfg)
        assert out == "Summary: ERROR: boom" and reason is None


def test_self_evolution_heuristic_and_rollback(tmp_path: Path) -> None:
    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    boilerplate = "\n".join(
        [f"INFO [worker] checking subsystem metadata cache entry number {i}" for i in range(30)]
    )
    for i in range(3):
        sample = f"{boilerplate}\nRUN {i}\nERROR: check failed on item {i}\n"
        raw_tok = count_tokens(sample)
        blob_id = store.save_blob(
            raw_text=sample,
            raw_tokens=raw_tok,
            command_sig="custom-check",
            tool_name="run_command",
        )
        store.record_event(
            session_id="s1",
            repo_id="r1",
            tool_name="run_command",
            command_sig="custom-check",
            raw_command="custom-check",
            filter_name="dedupe",
            engine="passthrough",
            raw_tokens=raw_tok,
            out_tokens=raw_tok,
            duration_ms=1.0,
            blob_id=blob_id,
        )

    outcomes = evolve_rules(store, min_samples=3, use_gemma=False)
    assert any(o["status"] == "activated" and o["origin"] == "heuristic" for o in outcomes)

    rules = list_rules(store, command_sig="custom-check")
    assert len(rules) == 1 and rules[0].active
    assert disable_rule(store, rules[0].rule_id)
    assert not list_rules(store, command_sig="custom-check")[0].active

    # Re-enable via new version then rollback
    r2 = store.save_rule(
        command_sig="custom-check",
        origin="heuristic",
        drop_patterns=["^INFO"],
        keep_patterns=[],
        head_lines=5,
        tail_lines=5,
        min_raw_tokens=200,
        sample_count=3,
        avg_reduction=0.6,
    )
    assert r2.version == 2
    restored = rollback_rule(store, "custom-check")
    assert restored is not None and restored.version == 1


def test_stop_hook_and_cli_commands(tmp_path: Path) -> None:
    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    blob_id = store.save_blob(
        raw_text="alpha\nbeta ERROR line\ngamma\n",
        raw_tokens=10,
        command_sig="demo",
        tool_name="run_command",
    )
    assert handle_stop_hook({"hookEventName": "Stop"}, repo_root=tmp_path, store=store) == {}

    runner = CliRunner()
    res_rep = runner.invoke(app, ["tokenwise", "report", "--cwd", str(tmp_path), "--json"])
    assert res_rep.exit_code == 0
    assert json.loads(res_rep.stdout)["events"] == 0

    res_rec = runner.invoke(
        app, ["tokenwise", "recall", blob_id, "--query", "ERROR", "--cwd", str(tmp_path)]
    )
    assert res_rec.exit_code == 0
    assert "beta ERROR line" in res_rec.stdout


def test_hook_script_fail_open() -> None:
    hook_path = Path("src/buddhi/assets/bootstrap/hooks/tokenwise_hook.py").resolve()
    proc = subprocess.run(
        [sys.executable, str(hook_path)],
        input="not-json",
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout.strip()) == {}


def test_pre_tool_use_wraps_run_command_and_skips_excluded(tmp_path: Path) -> None:
    from buddhi.tokenwise.engine import handle_pre_tool_use

    resp = handle_pre_tool_use(
        {
            "hookEventName": "PreToolUse",
            "conversationId": "c1",
            "toolCall": {
                "id": "tc-1",
                "name": "run_command",
                "args": {"CommandLine": "uv run pytest -q"},
            },
        },
        repo_root=tmp_path,
    )
    assert resp["decision"] == "allow"
    assert "buddhi.tokenwise.wrap" in resp["overwrite"]["CommandLine"]
    assert "--cmd-b64" in resp["overwrite"]["CommandLine"]

    # Skip daemon commands and recursive tokenwise/litert-lm calls
    for skip_args in (
        {"CommandLine": "npm run dev", "IsDaemon": True},
        {"CommandLine": "buddhi tokenwise report"},
        {"CommandLine": "litert-lm serve --port 9379"},
    ):
        assert (
            handle_pre_tool_use(
                {
                    "hookEventName": "PreToolUse",
                    "toolCall": {"id": "tc-skip", "name": "run_command", "args": skip_args},
                },
                repo_root=tmp_path,
            )
            == {}
        )


def test_two_stage_wrap_and_post_tool_use_handoff(tmp_path: Path) -> None:
    from buddhi.tokenwise.wrap import run_wrapped

    cmd = (
        f'{sys.executable} -c "import sys; '
        "print('\\n'.join(f'tests/t.py::test_{i} PASSED' for i in range(120))); "
        "print('FAILED tests/t.py::test_bad'); "
        'sys.exit(3)"'
    )
    rc = run_wrapped(
        raw_command=cmd,
        tool_call_id="tc-wrap-1",
        session_id="conv-wrap",
        repo_root=tmp_path,
    )
    assert rc == 3

    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    run = store.get_run("tc-wrap-1")
    assert run is not None
    assert run["exit_code"] == 3
    assert run["engine"] == "deterministic"
    assert run["blob_id"] is not None
    assert run["mirrored"] == 0

    with patch("buddhi.tokenwise.engine.mirror_to_duckdb") as mock_mirror:
        resp = handle_post_tool_use(
            {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-wrap",
                "toolCall": {"id": "tc-wrap-1", "name": "run_command", "args": {}},
            },
            repo_root=tmp_path,
            store=store,
        )
        assert resp == {}
        mock_mirror.assert_called_once()
        assert mock_mirror.call_args.kwargs["exit_code"] == 3

    run_after = store.get_run("tc-wrap-1")
    assert run_after is not None and run_after["mirrored"] == 1


def test_terminal_runner_subagent_metrics(tmp_path: Path) -> None:
    from buddhi.tokenwise.engine import handle_pre_tool_use

    store = TokenWiseStore(tmp_path / ".buddhi" / "tokenwise.db")
    pre = handle_pre_tool_use(
        {
            "hookEventName": "PreToolUse",
            "conversationId": "conv-sub",
            "toolCall": {
                "id": "sub-1",
                "name": "invoke_subagent",
                "args": {"TypeName": "terminal-runner", "Role": "Test Runner", "Model": "flash"},
            },
        },
        repo_root=tmp_path,
        store=store,
    )
    assert pre == {}

    with patch("buddhi.tokenwise.engine.mirror_subagent_to_duckdb") as mock_sub:
        post = handle_post_tool_use(
            {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-sub",
                "toolCall": {
                    "id": "sub-1",
                    "name": "invoke_subagent",
                    "args": {"TypeName": "terminal-runner"},
                },
            },
            repo_root=tmp_path,
            store=store,
        )
        assert post == {}
        mock_sub.assert_called_once()
        assert mock_sub.call_args.kwargs["type_name"] == "terminal-runner"
        assert mock_sub.call_args.kwargs["role"] == "Test Runner"
        assert mock_sub.call_args.kwargs["status"] == "ok"


def test_litert_single_instance_spawn_and_model_selection(tmp_path: Path) -> None:
    from buddhi.tokenwise.litert import ensure_litert_server, select_model

    assert select_model(["other-1", "gemma-4-E2B-it"], "gemma4-e2b") == "gemma-4-E2B-it"
    assert select_model(["gemma4-e2b", "gemma-4-E2B-it"], "gemma4-e2b") == "gemma4-e2b"

    # Server already running: never spawns
    with (
        patch("buddhi.tokenwise.litert.probe_litert_models", return_value=["gemma-4-E2B-it"]),
        patch("buddhi.tokenwise.litert._spawn_detached_server") as mock_spawn,
    ):
        model, err = ensure_litert_server(
            "http://127.0.0.1:9379", "gemma4-e2b", buddhi_home=tmp_path
        )
        assert model == "gemma-4-E2B-it" and err is None
        mock_spawn.assert_not_called()

    # Server down: spawns exactly once within cooldown
    with (
        patch("buddhi.tokenwise.litert.probe_litert_models", return_value=None),
        patch("buddhi.tokenwise.litert.shutil.which", return_value="litert-lm"),
        patch("buddhi.tokenwise.litert._spawn_detached_server", return_value=4242) as mock_spawn,
    ):
        m1, e1 = ensure_litert_server("http://127.0.0.1:9379", "gemma4-e2b", buddhi_home=tmp_path)
        m2, e2 = ensure_litert_server("http://127.0.0.1:9379", "gemma4-e2b", buddhi_home=tmp_path)
        assert m1 is None and e1 == "server_starting"
        assert m2 is None and e2 == "server_starting"
        assert mock_spawn.call_count == 1

