"""Tests for ``buddhi.core.context_manager`` (US4 / SC-003)."""

from __future__ import annotations

import pytest
from conftest import requires_sqlite_vec

from buddhi.core.context_manager import ContextManager, PromptMessage
from buddhi.core.db import CoreDatabase
from buddhi.core.errors import ContextBudgetExceededError


class _WordCounter:
    """Deterministic counter: 1 word = 1 token."""

    def count(self, text: str) -> int:
        return len(text.split())


def _words(n: int, prefix: str = "tok") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


@requires_sqlite_vec
def test_append_message_updates_recall_and_active_token_count(
    core_db: CoreDatabase,
) -> None:
    cm = ContextManager(core_db, "sess-1", token_counter=_WordCounter())
    status = cm.append_message("user", _words(100))
    assert status.active_tokens == 100
    assert status.warning is False
    assert status.evicted_count == 0

    stored = core_db.conn.execute(
        "SELECT active_token_count FROM session_state WHERE session_id = 'sess-1'"
    ).fetchone()[0]
    assert stored == 100
    msg_count = core_db.conn.execute(
        "SELECT COUNT(*) FROM recall_messages WHERE session_id = 'sess-1' AND is_evicted = 0"
    ).fetchone()[0]
    assert msg_count == 1


@requires_sqlite_vec
def test_warning_threshold_at_70_percent_without_eviction(
    core_db: CoreDatabase,
) -> None:
    cm = ContextManager(
        core_db, "sess-warn", max_token_budget=8000, token_counter=_WordCounter()
    )
    s1 = cm.append_message("user", _words(5599))
    assert s1.warning is False
    assert s1.evicted_count == 0

    s2 = cm.append_message("assistant", _words(1))
    assert s2.active_tokens == 5600
    assert s2.utilization == pytest.approx(0.70)
    assert s2.warning is True
    assert s2.evicted_count == 0


@requires_sqlite_vec
def test_eviction_at_95_percent_folds_into_summary_and_preserves_system(
    core_db: CoreDatabase,
) -> None:
    cm = ContextManager(
        core_db, "sess-evict", max_token_budget=8000, token_counter=_WordCounter()
    )
    cm.append_message("system", _words(100, "sys"))
    for idx in range(7):
        cm.append_message("user", _words(1000, f"m{idx}"))

    # Total = 7100 (< 7600)
    status = cm.append_message("assistant", _words(500, "trigger"))
    assert status.evicted_count >= 1
    assert status.active_tokens < 8000

    sys_evicted = core_db.conn.execute(
        "SELECT is_evicted FROM recall_messages WHERE session_id = 'sess-evict' AND role = 'system'"
    ).fetchone()[0]
    assert sys_evicted == 0

    evicted_rows = core_db.conn.execute(
        "SELECT COUNT(*) FROM recall_messages WHERE session_id = 'sess-evict' AND is_evicted = 1"
    ).fetchone()[0]
    assert evicted_rows == status.evicted_count

    summary = core_db.conn.execute(
        "SELECT recursive_summary FROM session_state WHERE session_id = 'sess-evict'"
    ).fetchone()[0]
    assert isinstance(summary, str) and len(summary) > 0

    window = cm.build_prompt_window()
    assert window.total_tokens <= 8000


@requires_sqlite_vec
def test_custom_summarizer_callback_used_on_eviction(core_db: CoreDatabase) -> None:
    captured: list[int] = []

    def fake_summarizer(prev: str, evicted: list[PromptMessage]) -> str:
        captured.append(len(evicted))
        return f"summary:{len(evicted)}"

    cm = ContextManager(
        core_db,
        "sess-sum",
        max_token_budget=8000,
        token_counter=_WordCounter(),
        summarizer=fake_summarizer,
    )
    for idx in range(8):
        cm.append_message("user", _words(1000, f"u{idx}"))

    assert captured and captured[0] >= 1
    summary = core_db.conn.execute(
        "SELECT recursive_summary FROM session_state WHERE session_id = 'sess-sum'"
    ).fetchone()[0]
    assert summary.startswith("summary:")


@requires_sqlite_vec
def test_build_prompt_window_truncates_oversized_single_message_and_rejects_oversized_system(
    core_db: CoreDatabase,
) -> None:
    cm = ContextManager(core_db, "sess-big", max_token_budget=8000)
    cm.append_message("user", "x " * 10000)
    window = cm.build_prompt_window()
    assert window.total_tokens <= 8000

    cm_sys = ContextManager(
        core_db,
        "sess-sys-over",
        max_token_budget=100,
        working_context=_words(150, "fixed"),
        token_counter=_WordCounter(),
    )
    with pytest.raises(ContextBudgetExceededError):
        cm_sys.build_prompt_window()
