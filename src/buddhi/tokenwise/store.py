"""Per-repo SQLite store for TokenWise blobs, events, repeat-reads, and learned rules."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from buddhi.core.paths import compute_repo_id

_DEFAULT_MAX_BLOBS = 500
_DEFAULT_MAX_EVENTS = 5000

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tw_blobs (
    blob_id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    command_sig TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    raw_tokens INTEGER NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS tw_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    session_id TEXT NOT NULL,
    repo_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    command_sig TEXT NOT NULL,
    raw_command TEXT NOT NULL,
    filter_name TEXT NOT NULL,
    engine TEXT NOT NULL,
    fallback_reason TEXT,
    raw_tokens INTEGER NOT NULL,
    out_tokens INTEGER NOT NULL,
    saved_tokens INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    blob_id TEXT,
    rule_id TEXT
) STRICT;

CREATE TABLE IF NOT EXISTS tw_reads (
    session_id TEXT NOT NULL,
    read_key TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    step_idx INTEGER NOT NULL,
    noted INTEGER NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (session_id, read_key)
) STRICT;

CREATE TABLE IF NOT EXISTS tw_rules (
    rule_id TEXT PRIMARY KEY,
    command_sig TEXT NOT NULL,
    version INTEGER NOT NULL,
    active INTEGER NOT NULL,
    origin TEXT NOT NULL,
    drop_patterns_json TEXT NOT NULL,
    keep_patterns_json TEXT NOT NULL,
    head_lines INTEGER NOT NULL,
    tail_lines INTEGER NOT NULL,
    min_raw_tokens INTEGER NOT NULL,
    sample_count INTEGER NOT NULL,
    avg_reduction REAL NOT NULL,
    created_at TEXT NOT NULL,
    notes TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS idx_tw_events_ts ON tw_events (ts);
CREATE INDEX IF NOT EXISTS idx_tw_events_sig ON tw_events (command_sig);
CREATE INDEX IF NOT EXISTS idx_tw_blobs_sig ON tw_blobs (command_sig);
CREATE INDEX IF NOT EXISTS idx_tw_rules_sig ON tw_rules (command_sig, active);

CREATE TABLE IF NOT EXISTS tw_runs (
    tool_call_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    command_sig TEXT NOT NULL,
    raw_command TEXT NOT NULL,
    filter_name TEXT NOT NULL,
    engine TEXT NOT NULL,
    raw_tokens INTEGER NOT NULL,
    det_tokens INTEGER NOT NULL,
    out_tokens INTEGER NOT NULL,
    saved_tokens INTEGER NOT NULL,
    exit_code INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    blob_id TEXT,
    rule_id TEXT,
    det_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    mirrored INTEGER NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS tw_subagents (
    tool_call_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    type_name TEXT NOT NULL,
    role TEXT NOT NULL,
    model TEXT NOT NULL,
    started_at_ms REAL NOT NULL,
    created_at TEXT NOT NULL
) STRICT;
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def tokenwise_db_path(repo_root: Path | str) -> Path:
    return Path(repo_root).resolve() / ".buddhi" / "tokenwise.db"


@dataclass(slots=True)
class LearnedRule:
    rule_id: str
    command_sig: str
    version: int
    active: bool
    origin: str
    drop_patterns: list[str]
    keep_patterns: list[str]
    head_lines: int
    tail_lines: int
    min_raw_tokens: int
    sample_count: int
    avg_reduction: float
    created_at: str
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "command_sig": self.command_sig,
            "version": self.version,
            "active": self.active,
            "origin": self.origin,
            "drop_patterns": self.drop_patterns,
            "keep_patterns": self.keep_patterns,
            "head_lines": self.head_lines,
            "tail_lines": self.tail_lines,
            "min_raw_tokens": self.min_raw_tokens,
            "sample_count": self.sample_count,
            "avg_reduction": round(self.avg_reduction, 4),
            "created_at": self.created_at,
            "notes": self.notes,
        }


@dataclass(slots=True)
class SeenRead:
    sha256: str
    step_idx: int
    noted: bool


class TokenWiseStore:
    """SQLite-backed per-repo storage for TokenWise."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA trusted_schema=OFF")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    # --- Blobs (recall) ---

    def save_blob(
        self,
        *,
        raw_text: str,
        raw_tokens: int,
        command_sig: str,
        tool_name: str,
        max_blobs: int = _DEFAULT_MAX_BLOBS,
    ) -> str:
        digest = sha256_text(raw_text)
        blob_id = digest[:10]
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tw_blobs
                    (blob_id, sha256, command_sig, tool_name, raw_text, raw_tokens, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (blob_id, digest, command_sig, tool_name, raw_text, raw_tokens, now),
            )
            conn.execute(
                """
                DELETE FROM tw_blobs
                WHERE blob_id NOT IN (
                    SELECT blob_id FROM tw_blobs ORDER BY created_at DESC LIMIT ?
                )
                """,
                (max_blobs,),
            )
        return blob_id

    def get_blob(self, blob_id: str) -> dict[str, Any] | None:
        cleaned = blob_id.strip()
        if not cleaned:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT blob_id, sha256, command_sig, tool_name, raw_text, raw_tokens, created_at
                FROM tw_blobs
                WHERE blob_id = ? OR blob_id LIKE ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (cleaned, f"{cleaned}%"),
            ).fetchone()
        return dict(row) if row is not None else None

    def get_samples_for_sig(self, command_sig: str, limit: int = 8) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT raw_text FROM tw_blobs
                WHERE command_sig = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (command_sig, limit),
            ).fetchall()
        return [str(r["raw_text"]) for r in rows]

    # --- Events ---

    def record_event(
        self,
        *,
        session_id: str,
        repo_id: str,
        tool_name: str,
        command_sig: str,
        raw_command: str,
        filter_name: str,
        engine: str,
        raw_tokens: int,
        out_tokens: int,
        duration_ms: float,
        fallback_reason: str | None = None,
        blob_id: str | None = None,
        rule_id: str | None = None,
        max_events: int = _DEFAULT_MAX_EVENTS,
    ) -> int:
        saved_tokens = max(0, raw_tokens - out_tokens)
        ts = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tw_events (
                    ts, session_id, repo_id, tool_name, command_sig, raw_command,
                    filter_name, engine, fallback_reason, raw_tokens, out_tokens,
                    saved_tokens, duration_ms, blob_id, rule_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    session_id,
                    repo_id,
                    tool_name,
                    command_sig,
                    raw_command[:500],
                    filter_name,
                    engine,
                    fallback_reason,
                    int(raw_tokens),
                    int(out_tokens),
                    int(saved_tokens),
                    round(float(duration_ms), 3),
                    blob_id,
                    rule_id,
                ),
            )
            event_id = int(cur.lastrowid or 0)
            if event_id % 100 == 0:
                conn.execute(
                    """
                    DELETE FROM tw_events
                    WHERE id NOT IN (SELECT id FROM tw_events ORDER BY id DESC LIMIT ?)
                    """,
                    (max_events,),
                )
        return event_id

    def fetch_events(self, *, days: int | None = None, limit: int = 5000) -> list[dict[str, Any]]:
        params: list[Any] = []
        where = ""
        if days is not None and days > 0:
            from datetime import timedelta

            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            where = "WHERE ts >= ?"
            params.append(cutoff)
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM tw_events {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def candidate_signatures(
        self,
        *,
        min_samples: int = 3,
        max_avg_reduction: float = 0.55,
        min_avg_tokens: int = 300,
    ) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    command_sig,
                    COUNT(*) AS count,
                    AVG(raw_tokens) AS avg_raw,
                    AVG(saved_tokens * 1.0 / CASE WHEN raw_tokens > 0 THEN raw_tokens ELSE 1 END)
                        AS avg_reduction
                FROM tw_events
                WHERE engine NOT IN ('repeat-read')
                  AND command_sig != ''
                  AND raw_tokens >= ?
                GROUP BY command_sig
                HAVING COUNT(*) >= ? AND avg_reduction < ?
                ORDER BY (AVG(raw_tokens) * COUNT(*)) DESC
                """,
                (min_avg_tokens, min_samples, max_avg_reduction),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Repeat reads ---

    def get_seen_read(self, session_id: str, read_key: str) -> SeenRead | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT sha256, step_idx, noted FROM tw_reads
                WHERE session_id = ? AND read_key = ?
                """,
                (session_id, read_key),
            ).fetchone()
        if row is None:
            return None
        return SeenRead(
            sha256=str(row["sha256"]),
            step_idx=int(row["step_idx"]),
            noted=bool(row["noted"]),
        )

    def put_seen_read(
        self, session_id: str, read_key: str, *, sha256: str, step_idx: int, noted: bool
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tw_reads
                    (session_id, read_key, sha256, step_idx, noted, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, read_key, sha256, int(step_idx), 1 if noted else 0, utc_now_iso()),
            )

    # --- Learned rules ---

    def _row_to_rule(self, row: sqlite3.Row) -> LearnedRule:
        return LearnedRule(
            rule_id=str(row["rule_id"]),
            command_sig=str(row["command_sig"]),
            version=int(row["version"]),
            active=bool(row["active"]),
            origin=str(row["origin"]),
            drop_patterns=list(json.loads(str(row["drop_patterns_json"]))),
            keep_patterns=list(json.loads(str(row["keep_patterns_json"]))),
            head_lines=int(row["head_lines"]),
            tail_lines=int(row["tail_lines"]),
            min_raw_tokens=int(row["min_raw_tokens"]),
            sample_count=int(row["sample_count"]),
            avg_reduction=float(row["avg_reduction"]),
            created_at=str(row["created_at"]),
            notes=str(row["notes"]),
        )

    def get_active_rule(self, command_sig: str) -> LearnedRule | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM tw_rules
                WHERE command_sig = ? AND active = 1
                ORDER BY version DESC
                LIMIT 1
                """,
                (command_sig,),
            ).fetchone()
        return self._row_to_rule(row) if row is not None else None

    def save_rule(
        self,
        *,
        command_sig: str,
        origin: str,
        drop_patterns: list[str],
        keep_patterns: list[str],
        head_lines: int,
        tail_lines: int,
        min_raw_tokens: int,
        sample_count: int,
        avg_reduction: float,
        notes: str = "",
        activate: bool = True,
    ) -> LearnedRule:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT MAX(version) AS v FROM tw_rules WHERE command_sig = ?",
                (command_sig,),
            ).fetchone()
            next_ver = int(row["v"] or 0) + 1 if row else 1
            rule_id = f"tw-{uuid.uuid4().hex[:8]}"
            now = utc_now_iso()
            if activate:
                conn.execute(
                    "UPDATE tw_rules SET active = 0 WHERE command_sig = ?",
                    (command_sig,),
                )
            conn.execute(
                """
                INSERT INTO tw_rules (
                    rule_id, command_sig, version, active, origin,
                    drop_patterns_json, keep_patterns_json, head_lines, tail_lines,
                    min_raw_tokens, sample_count, avg_reduction, created_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rule_id,
                    command_sig,
                    next_ver,
                    1 if activate else 0,
                    origin,
                    json.dumps(drop_patterns),
                    json.dumps(keep_patterns),
                    int(head_lines),
                    int(tail_lines),
                    int(min_raw_tokens),
                    int(sample_count),
                    float(avg_reduction),
                    now,
                    notes,
                ),
            )
        return LearnedRule(
            rule_id=rule_id,
            command_sig=command_sig,
            version=next_ver,
            active=activate,
            origin=origin,
            drop_patterns=drop_patterns,
            keep_patterns=keep_patterns,
            head_lines=head_lines,
            tail_lines=tail_lines,
            min_raw_tokens=min_raw_tokens,
            sample_count=sample_count,
            avg_reduction=avg_reduction,
            created_at=now,
            notes=notes,
        )

    def list_rules(self, *, command_sig: str | None = None) -> list[LearnedRule]:
        with self._connect() as conn:
            if command_sig:
                rows = conn.execute(
                    "SELECT * FROM tw_rules WHERE command_sig = ? ORDER BY version DESC",
                    (command_sig,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM tw_rules ORDER BY command_sig ASC, version DESC"
                ).fetchall()
        return [self._row_to_rule(r) for r in rows]

    def set_rule_active(self, rule_id: str, active: bool) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT command_sig FROM tw_rules WHERE rule_id = ?",
                (rule_id,),
            ).fetchone()
            if row is None:
                return False
            if active:
                conn.execute(
                    "UPDATE tw_rules SET active = 0 WHERE command_sig = ?",
                    (row["command_sig"],),
                )
            conn.execute(
                "UPDATE tw_rules SET active = ? WHERE rule_id = ?",
                (1 if active else 0, rule_id),
            )
        return True

    def rollback_sig(self, command_sig: str) -> LearnedRule | None:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tw_rules WHERE command_sig = ? ORDER BY version DESC",
                (command_sig,),
            ).fetchall()
            if not rows:
                return None
            active_idx = next((i for i, r in enumerate(rows) if r["active"]), None)
            conn.execute(
                "UPDATE tw_rules SET active = 0 WHERE command_sig = ?",
                (command_sig,),
            )
            if active_idx is None:
                return None
            prev_idx = active_idx + 1
            if prev_idx >= len(rows):
                return None
            target = rows[prev_idx]
            conn.execute(
                "UPDATE tw_rules SET active = 1 WHERE rule_id = ?",
                (target["rule_id"],),
            )
            target = conn.execute(
                "SELECT * FROM tw_rules WHERE rule_id = ?",
                (target["rule_id"],),
            ).fetchone()
        return self._row_to_rule(target) if target is not None else None


    # --- Two-stage wrapper runs & subagent spans ---

    def save_run(
        self,
        *,
        tool_call_id: str,
        session_id: str,
        tool_name: str,
        command_sig: str,
        raw_command: str,
        filter_name: str,
        engine: str,
        raw_tokens: int,
        det_tokens: int,
        out_tokens: int,
        exit_code: int,
        duration_ms: float,
        blob_id: str | None = None,
        rule_id: str | None = None,
        det_text: str = "",
        max_runs: int = 500,
    ) -> None:
        if not tool_call_id:
            return
        saved_tokens = max(0, raw_tokens - out_tokens)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tw_runs (
                    tool_call_id, session_id, tool_name, command_sig, raw_command,
                    filter_name, engine, raw_tokens, det_tokens, out_tokens,
                    saved_tokens, exit_code, duration_ms, blob_id, rule_id,
                    det_text, created_at, mirrored
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    tool_call_id,
                    session_id,
                    tool_name,
                    command_sig,
                    raw_command[:500],
                    filter_name,
                    engine,
                    int(raw_tokens),
                    int(det_tokens),
                    int(out_tokens),
                    int(saved_tokens),
                    int(exit_code),
                    round(float(duration_ms), 3),
                    blob_id,
                    rule_id,
                    det_text[:64000],
                    utc_now_iso(),
                ),
            )
            conn.execute(
                """
                DELETE FROM tw_runs
                WHERE tool_call_id NOT IN (
                    SELECT tool_call_id FROM tw_runs ORDER BY created_at DESC LIMIT ?
                )
                """,
                (max_runs,),
            )

    def get_run(self, tool_call_id: str) -> dict[str, Any] | None:
        if not tool_call_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM tw_runs WHERE tool_call_id = ? LIMIT 1",
                (tool_call_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def mark_run_mirrored(
        self,
        tool_call_id: str,
        *,
        engine: str | None = None,
        filter_name: str | None = None,
        out_tokens: int | None = None,
        saved_tokens: int | None = None,
    ) -> None:
        if not tool_call_id:
            return
        with self._connect() as conn:
            if engine is not None and out_tokens is not None and saved_tokens is not None:
                conn.execute(
                    """
                    UPDATE tw_runs
                    SET mirrored = 1,
                        engine = ?,
                        filter_name = COALESCE(?, filter_name),
                        out_tokens = ?,
                        saved_tokens = ?
                    WHERE tool_call_id = ?
                    """,
                    (engine, filter_name, int(out_tokens), int(saved_tokens), tool_call_id),
                )
            else:
                conn.execute(
                    "UPDATE tw_runs SET mirrored = 1 WHERE tool_call_id = ?",
                    (tool_call_id,),
                )

    def save_subagent_start(
        self,
        *,
        tool_call_id: str,
        session_id: str,
        type_name: str,
        role: str,
        model: str,
        started_at_ms: float,
    ) -> None:
        if not tool_call_id:
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO tw_subagents (
                    tool_call_id, session_id, type_name, role, model, started_at_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tool_call_id,
                    session_id,
                    type_name,
                    role[:120],
                    model[:80],
                    float(started_at_ms),
                    utc_now_iso(),
                ),
            )

    def pop_subagent_start(self, tool_call_id: str) -> dict[str, Any] | None:
        if not tool_call_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM tw_subagents WHERE tool_call_id = ? LIMIT 1",
                (tool_call_id,),
            ).fetchone()
            if row is not None:
                conn.execute(
                    "DELETE FROM tw_subagents WHERE tool_call_id = ?",
                    (tool_call_id,),
                )
        return dict(row) if row is not None else None


def mirror_to_duckdb(
    *,
    repo_root: Path | str,
    tool_name: str,
    command_sig: str,
    engine: str,
    filter_name: str,
    raw_tokens: int,
    out_tokens: int,
    saved_tokens: int,
    duration_ms: float,
    fallback_reason: str | None = None,
    exit_code: int | None = None,
) -> None:
    """Best-effort mirror of TokenWise savings event into Buddhi DuckDB metrics store."""
    try:
        from buddhi.metrics import is_duckdb_available, record_event

        if not is_duckdb_available():
            return
        status = "error" if (exit_code is not None and exit_code != 0) else "ok"
        meta: dict[str, Any] = {
            "engine": engine,
            "filter": filter_name,
            "raw_tokens": raw_tokens,
            "out_tokens": out_tokens,
            "saved_tokens": saved_tokens,
            "fallback_reason": fallback_reason,
        }
        if exit_code is not None:
            meta["exit_code"] = exit_code
        record_event(
            source="tokenwise",
            tool_or_cmd=tool_name,
            action=command_sig or filter_name,
            repo_id=compute_repo_id(repo_root),
            est_tokens=saved_tokens,
            duration_ms=duration_ms,
            status=status,
            metadata=meta,
        )
    except Exception:
        return


def mirror_subagent_to_duckdb(
    *,
    repo_root: Path | str,
    type_name: str,
    role: str,
    model: str,
    duration_ms: float,
    status: str = "ok",
) -> None:
    """Best-effort mirror of subagent delegation (e.g. terminal-runner) into DuckDB."""
    try:
        from buddhi.metrics import is_duckdb_available, record_event

        if not is_duckdb_available():
            return
        record_event(
            source="subagent",
            tool_or_cmd=type_name,
            action=role or type_name,
            repo_id=compute_repo_id(repo_root),
            est_tokens=0,
            duration_ms=duration_ms,
            status=status,
            metadata={
                "type_name": type_name,
                "role": role,
                "model": model,
            },
        )
    except Exception:
        return
