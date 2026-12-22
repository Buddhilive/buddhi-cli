"""Tests for headless `buddhi exec` result JSON schema and exit codes."""

from __future__ import annotations

from buddhi.core.headless import EXIT_INTERRUPTED, EXIT_OK, build_result_payload


def test_result_payload_schema_matches_contract() -> None:
    payload = build_result_payload(
        status="passed",
        stop_reason="verified",
        final_text="Done.",
        session_id="thr_1",
        turn_id="trn_1",
        model="gemma-4-E4B-it",
        workspace="/repo",
        exit_code=EXIT_OK,
    )
    assert payload["type"] == "result"
    assert payload["status"] == "passed"
    assert payload["stopReason"] == "verified"
    assert payload["exitCode"] == 0
    assert payload["model"] == "gemma-4-E4B-it"


def test_interrupted_exit_code_constant() -> None:
    assert EXIT_INTERRUPTED == 130
