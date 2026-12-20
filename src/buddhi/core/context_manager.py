"""MemGPT-style 8,000-token context paging manager for ``buddhi.core``."""

from __future__ import annotations

import datetime
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from buddhi.core.errors import ContextBudgetExceededError

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase

DEFAULT_MAX_TOKEN_BUDGET = 8000
WARNING_THRESHOLD_RATIO = 0.70
FLUSH_THRESHOLD_RATIO = 0.95


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class TokenCounter(Protocol):
    """Protocol for estimating token counts."""

    def count(self, text: str) -> int: ...


class HeuristicTokenCounter:
    """Fast calibrated heuristic (~4 chars/token) used when no model tokenizer is bound."""

    def count(self, text: str) -> int:
        if not text:
            return 0
        return max(1, math.ceil(len(text) / 4))


@dataclass(frozen=True)
class PromptMessage:
    """A single message in the recall buffer or assembled prompt window."""

    role: str
    content: str
    token_count: int


@dataclass(frozen=True)
class ContextStatus:
    """State snapshot returned after appending a message."""

    session_id: str
    active_tokens: int
    max_token_budget: int
    utilization: float
    warning: bool
    evicted_count: int


@dataclass(frozen=True)
class PromptWindow:
    """Assembled prompt window guaranteed to satisfy ``total_tokens <= max_token_budget``."""

    messages: list[PromptMessage]
    total_tokens: int
    max_token_budget: int


def _extractive_summarize(
    previous_summary: str,
    evicted: Sequence[PromptMessage],
    *,
    max_summary_tokens: int,
    counter: TokenCounter,
) -> str:
    lines: list[str] = []
    if previous_summary.strip():
        lines.extend(previous_summary.strip().splitlines())
    for msg in evicted:
        snippet = " ".join(msg.content.split())
        if len(snippet) > 120:
            snippet = snippet[:117] + "..."
        lines.append(f"- [{msg.role}] {snippet}")

    summary = "\n".join(lines)
    while lines and counter.count(summary) > max_summary_tokens:
        lines.pop(0)
        summary = "\n".join(lines)
    if counter.count(summary) > max_summary_tokens:
        char_cap = max(16, max_summary_tokens * 4)
        summary = summary[:char_cap]
    return summary


class ContextManager:
    """Enforces an 8K token budget with 70% warning and 95% eviction/summarization."""

    def __init__(
        self,
        db: CoreDatabase,
        session_id: str,
        *,
        max_token_budget: int = DEFAULT_MAX_TOKEN_BUDGET,
        working_context: str = "",
        token_counter: TokenCounter | None = None,
        summarizer: Callable[[str, list[PromptMessage]], str] | None = None,
    ) -> None:
        if max_token_budget < 1:
            raise ValueError("max_token_budget must be >= 1")
        self.db = db
        self.session_id = session_id
        self.max_token_budget = max_token_budget
        self.warning_threshold = int(max_token_budget * WARNING_THRESHOLD_RATIO)
        self.flush_threshold = int(max_token_budget * FLUSH_THRESHOLD_RATIO)
        self.counter: TokenCounter = token_counter or HeuristicTokenCounter()
        self._summarizer = summarizer
        self._ensure_session(working_context=working_context)

    def _ensure_session(self, *, working_context: str = "") -> None:
        now = _utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO session_state (
                    session_id, working_context, recursive_summary,
                    active_token_count, max_token_budget, updated_at
                )
                VALUES (?, ?, '', 0, ?, ?)
                ON CONFLICT(session_id) DO NOTHING
                """,
                (self.session_id, working_context, self.max_token_budget, now),
            )

    def _compute_active_tokens(self) -> int:
        row = self.db.conn.execute(
            "SELECT working_context, recursive_summary FROM session_state WHERE session_id = ?",
            (self.session_id,),
        ).fetchone()
        working_tokens = self.counter.count(str(row["working_context"])) if row else 0
        summary_tokens = self.counter.count(str(row["recursive_summary"])) if row else 0
        msg_tokens = int(
            self.db.conn.execute(
                "SELECT COALESCE(SUM(token_count), 0) FROM recall_messages "
                "WHERE session_id = ? AND is_evicted = 0",
                (self.session_id,),
            ).fetchone()[0]
        )
        return working_tokens + summary_tokens + msg_tokens

    def append_message(self, role: str, content: str) -> ContextStatus:
        """Append a message atomically, emitting warning at 70% and evicting at 95%."""
        if role not in ("system", "user", "assistant", "tool"):
            raise ValueError(f"Unsupported role: {role!r}")

        token_count = self.counter.count(content)
        now = _utc_now_iso()
        evicted_count = 0

        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO recall_messages (
                    session_id, role, content, token_count, is_evicted, created_at
                )
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (self.session_id, role, content, token_count, now),
            )
            active_tokens = self._compute_active_tokens()

            if active_tokens >= self.flush_threshold:
                state_row = conn.execute(
                    "SELECT working_context, recursive_summary FROM session_state "
                    "WHERE session_id = ?",
                    (self.session_id,),
                ).fetchone()
                prev_summary = str(state_row["recursive_summary"]) if state_row else ""

                evictable = conn.execute(
                    """
                    SELECT id, role, content, token_count
                    FROM recall_messages
                    WHERE session_id = ? AND is_evicted = 0 AND role != 'system'
                    ORDER BY id ASC
                    """,
                    (self.session_id,),
                ).fetchall()

                target_tokens = self.warning_threshold
                evicted_ids: list[int] = []
                evicted_msgs: list[PromptMessage] = []
                running_tokens = active_tokens

                for erow in evictable:
                    if running_tokens < target_tokens:
                        break
                    evicted_ids.append(int(erow["id"]))
                    evicted_msgs.append(
                        PromptMessage(
                            role=str(erow["role"]),
                            content=str(erow["content"]),
                            token_count=int(erow["token_count"]),
                        )
                    )
                    running_tokens -= int(erow["token_count"])

                if evicted_ids:
                    placeholders = ",".join("?" * len(evicted_ids))
                    conn.execute(
                        f"UPDATE recall_messages SET is_evicted = 1 WHERE id IN ({placeholders})",
                        evicted_ids,
                    )
                    max_summary_tokens = min(1000, max(64, self.max_token_budget // 8))
                    if self._summarizer is not None:
                        new_summary = self._summarizer(prev_summary, evicted_msgs)
                    else:
                        new_summary = _extractive_summarize(
                            prev_summary,
                            evicted_msgs,
                            max_summary_tokens=max_summary_tokens,
                            counter=self.counter,
                        )
                    conn.execute(
                        "UPDATE session_state SET recursive_summary = ?, updated_at = ? "
                        "WHERE session_id = ?",
                        (new_summary, now, self.session_id),
                    )
                    evicted_count = len(evicted_ids)
                    active_tokens = self._compute_active_tokens()

            conn.execute(
                "UPDATE session_state SET active_token_count = ?, updated_at = ? "
                "WHERE session_id = ?",
                (active_tokens, now, self.session_id),
            )

        utilization = active_tokens / self.max_token_budget
        warning = active_tokens >= self.warning_threshold
        return ContextStatus(
            session_id=self.session_id,
            active_tokens=active_tokens,
            max_token_budget=self.max_token_budget,
            utilization=utilization,
            warning=warning,
            evicted_count=evicted_count,
        )

    def _truncate_to_budget(self, text: str, max_tokens: int) -> str:
        if max_tokens <= 0:
            return ""
        marker = "...[truncated]"
        marker_tokens = self.counter.count(marker)
        if max_tokens <= marker_tokens:
            return marker[: max_tokens * 4]
        allowed_chars = max(0, (max_tokens - marker_tokens) * 4)
        candidate = text[:allowed_chars] + marker
        while candidate and self.counter.count(candidate) > max_tokens:
            allowed_chars = max(0, allowed_chars - 16)
            candidate = (text[:allowed_chars] + marker) if allowed_chars > 0 else marker
        return candidate

    def build_prompt_window(self) -> PromptWindow:
        """Assemble ``[system + working_context + recursive_summary + active messages]``.

        Hard-enforces ``total_tokens <= max_token_budget``.
        """
        state = self.db.conn.execute(
            "SELECT working_context, recursive_summary FROM session_state WHERE session_id = ?",
            (self.session_id,),
        ).fetchone()
        working_context = str(state["working_context"]) if state else ""
        recursive_summary = str(state["recursive_summary"]) if state else ""

        rows = self.db.conn.execute(
            """
            SELECT role, content, token_count
            FROM recall_messages
            WHERE session_id = ? AND is_evicted = 0
            ORDER BY id ASC
            """,
            (self.session_id,),
        ).fetchall()

        window: list[PromptMessage] = []
        total_tokens = 0

        # 1. Fixed prefix: system messages + working_context
        for row in rows:
            if str(row["role"]) == "system":
                tc = int(row["token_count"])
                window.append(
                    PromptMessage(
                        role="system", content=str(row["content"]), token_count=tc
                    )
                )
                total_tokens += tc

        if working_context:
            wc_tokens = self.counter.count(working_context)
            window.append(
                PromptMessage(
                    role="system", content=working_context, token_count=wc_tokens
                )
            )
            total_tokens += wc_tokens

        if total_tokens > self.max_token_budget:
            raise ContextBudgetExceededError(
                f"Immutable system/working context ({total_tokens} tokens) exceeds "
                f"max_token_budget ({self.max_token_budget})."
            )

        # 2. Recursive summary
        if recursive_summary:
            remaining = self.max_token_budget - total_tokens
            sum_text = f"[Summary]\n{recursive_summary}"
            sum_tokens = self.counter.count(sum_text)
            if sum_tokens > remaining:
                sum_text = self._truncate_to_budget(sum_text, remaining)
                sum_tokens = self.counter.count(sum_text)
            if sum_tokens > 0:
                window.append(
                    PromptMessage(
                        role="system", content=sum_text, token_count=sum_tokens
                    )
                )
                total_tokens += sum_tokens

        # 3. Non-evicted non-system recall messages (truncate single oversized message if needed)
        for row in rows:
            if str(row["role"]) == "system":
                continue
            remaining = self.max_token_budget - total_tokens
            if remaining <= 0:
                break
            role = str(row["role"])
            content = str(row["content"])
            tc = int(row["token_count"])
            if tc > remaining:
                content = self._truncate_to_budget(content, remaining)
                tc = self.counter.count(content)
            window.append(PromptMessage(role=role, content=content, token_count=tc))
            total_tokens += tc

        if total_tokens > self.max_token_budget:
            raise ContextBudgetExceededError(
                f"Assembled prompt window ({total_tokens} tokens) exceeded "
                f"max_token_budget ({self.max_token_budget})."
            )
        assert total_tokens <= self.max_token_budget
        return PromptWindow(
            messages=window,
            total_tokens=total_tokens,
            max_token_budget=self.max_token_budget,
        )
