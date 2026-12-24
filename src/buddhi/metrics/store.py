"""DuckDB metrics store with lock-safe JSONL spool fallback and analytics queries."""

from __future__ import annotations

import csv
import io
import json
import os
import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from buddhi.core.config import load_config
from buddhi.metrics.models import CapabilityInvocation, MetricEvent, is_duckdb_available

_PROCESS_SESSION_ID = uuid.uuid4().hex[:16]

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS metric_events (
    event_id VARCHAR PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL,
    session_id VARCHAR NOT NULL,
    repo_id VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    tool_or_cmd VARCHAR NOT NULL,
    action VARCHAR,
    phase VARCHAR,
    query_text VARCHAR,
    result_count INTEGER NOT NULL DEFAULT 0,
    gated_count INTEGER NOT NULL DEFAULT 0,
    est_tokens INTEGER NOT NULL DEFAULT 0,
    duration_ms DOUBLE NOT NULL DEFAULT 0.0,
    status VARCHAR NOT NULL DEFAULT 'ok',
    error_code VARCHAR,
    metadata_json VARCHAR NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS capability_invocations (
    event_id VARCHAR NOT NULL,
    capability_id VARCHAR NOT NULL,
    cap_type VARCHAR NOT NULL,
    cap_name VARCHAR NOT NULL,
    scope VARCHAR NOT NULL,
    rank INTEGER,
    score DOUBLE,
    role VARCHAR NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metric_events_ts ON metric_events (ts);
CREATE INDEX IF NOT EXISTS idx_metric_events_repo ON metric_events (repo_id);
CREATE INDEX IF NOT EXISTS idx_metric_events_source_tool ON metric_events (source, tool_or_cmd);
CREATE INDEX IF NOT EXISTS idx_cap_inv_cap_id ON capability_invocations (capability_id);
CREATE INDEX IF NOT EXISTS idx_cap_inv_event_id ON capability_invocations (event_id);
"""


def get_process_session_id() -> str:
    """Return the stable session UUID for this process (used by `buddhi-mcp`)."""
    return _PROCESS_SESSION_ID


def new_invocation_id() -> str:
    """Return a fresh short UUID for a single CLI invocation."""
    return uuid.uuid4().hex[:16]


def _is_lock_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "could not set lock" in msg
        or "lock on file" in msg
        or "used by another process" in msg
        or "conflicting lock" in msg
        or "cannot open file" in msg
    )


def _cutoff_iso(days: int | None) -> str | None:
    if days is None or days <= 0:
        return None
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _parse_capability_id(cap_id: str) -> tuple[str, str, str]:
    """Extract (scope, cap_type, cap_name) from canonical capability ID."""
    parts = cap_id.split(":")
    if parts[0] == "global" and len(parts) >= 3:
        return "global", parts[1], ":".join(parts[2:])
    if parts[0] == "repo" and len(parts) >= 4:
        return f"repo:{parts[1]}", parts[2], ":".join(parts[3:])
    if len(parts) == 2:
        return "", parts[0], parts[1]
    return "", "", cap_id


def build_invocation(
    event_id: str,
    capability_id: str,
    role: str,
    *,
    cap_type: str | None = None,
    cap_name: str | None = None,
    scope: str | None = None,
    rank: int | None = None,
    score: float | None = None,
) -> CapabilityInvocation:
    """Build a `CapabilityInvocation`, deriving type/name/scope from `capability_id` if omitted."""
    parsed_scope, parsed_type, parsed_name = _parse_capability_id(capability_id)
    return CapabilityInvocation(
        event_id=event_id,
        capability_id=capability_id,
        cap_type=cap_type or parsed_type,
        cap_name=cap_name or parsed_name,
        scope=scope or parsed_scope,
        role=role,
        rank=rank,
        score=score,
    )


class MetricsStore:
    """DuckDB-backed metrics store with lock-contention JSONL spool fallback."""

    def __init__(
        self,
        db_path: Path,
        *,
        spool_path: Path | None = None,
        retention_days: int | None = None,
        max_retries: int = 3,
    ) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.spool_path = (
            Path(spool_path).expanduser().resolve()
            if spool_path is not None
            else self.db_path.parent / "metrics-spool.jsonl"
        )
        self.retention_days = retention_days
        self.max_retries = max(1, max_retries)

    def _connect_with_retry(self, *, read_only: bool = False) -> Any:
        import duckdb

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        last_err: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                conn = duckdb.connect(str(self.db_path), read_only=read_only)
                if not read_only:
                    conn.execute(_SCHEMA_SQL)
                return conn
            except Exception as exc:
                last_err = exc
                if not _is_lock_error(exc) or attempt >= self.max_retries - 1:
                    raise
                time.sleep(0.025 * (attempt + 1) + random.uniform(0.0, 0.02))
        raise last_err if last_err else RuntimeError("Failed to open DuckDB metrics store")

    def _append_spool(self, event: MetricEvent) -> None:
        self.spool_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event.to_dict(), separators=(",", ":")) + "\n"
        with self.spool_path.open("a", encoding="utf-8") as fh:
            fh.write(line)

    def _count_spool(self) -> int:
        if not self.spool_path.is_file():
            return 0
        try:
            with self.spool_path.open("r", encoding="utf-8") as fh:
                return sum(1 for line in fh if line.strip())
        except OSError:
            return 0

    def _read_and_claim_spool(self) -> tuple[list[MetricEvent], Path | None]:
        if not self.spool_path.is_file():
            return [], None
        claimed = self.spool_path.with_name(f".metrics-spool.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        try:
            self.spool_path.replace(claimed)
        except OSError:
            return [], None

        events: list[MetricEvent] = []
        try:
            with claimed.open("r", encoding="utf-8") as fh:
                for raw in fh:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        events.append(MetricEvent.from_dict(json.loads(raw)))
                    except Exception:
                        continue
        except OSError:
            return [], claimed
        return events, claimed

    def _insert_events(self, conn: Any, events: list[MetricEvent]) -> int:
        if not events:
            return 0
        event_rows = [
            (
                ev.event_id,
                ev.ts,
                ev.session_id,
                ev.repo_id,
                ev.source,
                ev.tool_or_cmd,
                ev.action,
                ev.phase,
                ev.query_text,
                ev.result_count,
                ev.gated_count,
                ev.est_tokens,
                ev.duration_ms,
                ev.status,
                ev.error_code,
                ev.metadata_json,
            )
            for ev in events
        ]
        inv_rows = [
            (
                inv.event_id,
                inv.capability_id,
                inv.cap_type,
                inv.cap_name,
                inv.scope,
                inv.rank,
                inv.score,
                inv.role,
            )
            for ev in events
            for inv in ev.invocations
        ]
        conn.executemany(
            """
            INSERT OR IGNORE INTO metric_events (
                event_id, ts, session_id, repo_id, source, tool_or_cmd,
                action, phase, query_text, result_count, gated_count,
                est_tokens, duration_ms, status, error_code, metadata_json
            ) VALUES (?, CAST(? AS TIMESTAMPTZ), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            event_rows,
        )
        if inv_rows:
            conn.executemany(
                """
                INSERT INTO capability_invocations (
                    event_id, capability_id, cap_type, cap_name,
                    scope, rank, score, role
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                inv_rows,
            )
        return len(events)

    def _apply_retention(self, conn: Any, days: int | None) -> int:
        cutoff = _cutoff_iso(days)
        if cutoff is None:
            return 0
        deleted_row = conn.execute(
            "SELECT COUNT(*) FROM metric_events WHERE ts < CAST(? AS TIMESTAMPTZ)",
            [cutoff],
        ).fetchone()
        deleted = int(deleted_row[0]) if deleted_row else 0
        if deleted > 0:
            conn.execute(
                """
                DELETE FROM capability_invocations
                WHERE event_id IN (
                    SELECT event_id FROM metric_events WHERE ts < CAST(? AS TIMESTAMPTZ)
                )
                """,
                [cutoff],
            )
            conn.execute(
                "DELETE FROM metric_events WHERE ts < CAST(? AS TIMESTAMPTZ)",
                [cutoff],
            )
        return deleted

    def record(self, event: MetricEvent) -> str:
        """Write an event to DuckDB, or append to the JSONL spool on lock contention."""
        if not is_duckdb_available():
            return "disabled"
        try:
            conn = self._connect_with_retry(read_only=False)
        except Exception as exc:
            if _is_lock_error(exc):
                self._append_spool(event)
                return "spooled"
            raise

        try:
            # Flush any spooled events alongside this write
            spooled, claimed = self._read_and_claim_spool()
            batch = [*spooled, event]
            conn.begin()
            self._insert_events(conn, batch)
            if self.retention_days:
                self._apply_retention(conn, self.retention_days)
            conn.commit()
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            return "written"
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def flush_spool(self) -> int:
        """Ingest any queued JSONL spool events into DuckDB."""
        if not is_duckdb_available() or not self.spool_path.is_file():
            return 0
        conn = self._connect_with_retry(read_only=False)
        try:
            spooled, claimed = self._read_and_claim_spool()
            if not spooled:
                if claimed is not None:
                    claimed.unlink(missing_ok=True)
                return 0
            conn.begin()
            count = self._insert_events(conn, spooled)
            if self.retention_days:
                self._apply_retention(conn, self.retention_days)
            conn.commit()
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            return count
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def prune(self, days: int) -> int:
        """Delete events older than `days` days (flushes spool first)."""
        if not is_duckdb_available():
            return 0
        conn = self._connect_with_retry(read_only=False)
        try:
            spooled, claimed = self._read_and_claim_spool()
            conn.begin()
            if spooled:
                self._insert_events(conn, spooled)
            deleted = self._apply_retention(conn, days)
            conn.commit()
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            return deleted
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def status(self) -> dict[str, Any]:
        """Return diagnostic information about the metrics DB and spool."""
        info: dict[str, Any] = {
            "duckdb_available": is_duckdb_available(),
            "db_path": str(self.db_path),
            "db_exists": self.db_path.is_file(),
            "db_size_bytes": self.db_path.stat().st_size if self.db_path.is_file() else 0,
            "spool_path": str(self.spool_path),
            "spool_pending": self._count_spool(),
            "event_count": 0,
            "invocation_count": 0,
            "oldest_ts": None,
            "newest_ts": None,
        }
        if not info["duckdb_available"]:
            return info
        if not self.db_path.is_file() and info["spool_pending"] == 0:
            return info
        try:
            self.flush_spool()
            info["spool_pending"] = self._count_spool()
            info["db_exists"] = self.db_path.is_file()
            info["db_size_bytes"] = self.db_path.stat().st_size if self.db_path.is_file() else 0
            conn = self._connect_with_retry(read_only=False)
            try:
                ev_row = conn.execute(
                    "SELECT COUNT(*), MIN(ts)::VARCHAR, MAX(ts)::VARCHAR FROM metric_events"
                ).fetchone()
                inv_row = conn.execute("SELECT COUNT(*) FROM capability_invocations").fetchone()
                if ev_row:
                    info["event_count"] = int(ev_row[0] or 0)
                    info["oldest_ts"] = ev_row[1]
                    info["newest_ts"] = ev_row[2]
                if inv_row:
                    info["invocation_count"] = int(inv_row[0] or 0)
            finally:
                conn.close()
        except Exception as exc:
            info["error"] = str(exc)
        return info

    def _build_where(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
        alias: str = "",
    ) -> tuple[str, list[Any]]:
        prefix = f"{alias}." if alias else ""
        clauses: list[str] = []
        params: list[Any] = []
        cutoff = _cutoff_iso(days)
        if cutoff is not None:
            clauses.append(f"{prefix}ts >= CAST(? AS TIMESTAMPTZ)")
            params.append(cutoff)
        if repo_id and repo_id != "all":
            clauses.append(f"{prefix}repo_id = ?")
            params.append(repo_id)
        if not clauses:
            return "", params
        return "WHERE " + " AND ".join(clauses), params

    def _open_for_query(self) -> Any:
        try:
            self.flush_spool()
        except Exception:
            pass
        return self._connect_with_retry(read_only=False)

    def list_repos(self) -> list[str]:
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return []
        conn = self._open_for_query()
        try:
            rows = conn.execute(
                "SELECT DISTINCT repo_id FROM metric_events WHERE repo_id <> '' ORDER BY repo_id"
            ).fetchall()
            return [str(r[0]) for r in rows]
        finally:
            conn.close()

    def query_overview(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
    ) -> dict[str, Any]:
        """Compute KPI summary and daily event trend buckets."""
        empty: dict[str, Any] = {
            "total_events": 0,
            "mcp_events": 0,
            "cli_events": 0,
            "error_events": 0,
            "avg_duration_ms": 0.0,
            "p95_duration_ms": 0.0,
            "total_tokens": 0,
            "total_gated": 0,
            "unique_capabilities": 0,
            "unique_repos": 0,
            "daily_trend": [],
        }
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return empty
        conn = self._open_for_query()
        try:
            where, params = self._build_where(days=days, repo_id=repo_id)
            row = conn.execute(
                f"""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN source = 'mcp' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN source = 'cli' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END),
                    COALESCE(AVG(duration_ms), 0.0),
                    COALESCE(QUANTILE_CONT(duration_ms, 0.95), 0.0),
                    COALESCE(SUM(est_tokens), 0),
                    COALESCE(SUM(gated_count), 0),
                    COUNT(DISTINCT NULLIF(repo_id, ''))
                FROM metric_events
                {where}
                """,
                params,
            ).fetchone()

            where_e, params_e = self._build_where(days=days, repo_id=repo_id, alias="e")
            cap_row = conn.execute(
                f"""
                SELECT COUNT(DISTINCT ci.capability_id)
                FROM capability_invocations ci
                JOIN metric_events e ON e.event_id = ci.event_id
                {where_e}
                """,
                params_e,
            ).fetchone()

            trend_rows = conn.execute(
                f"""
                SELECT
                    STRFTIME(ts, '%Y-%m-%d') AS day,
                    COUNT(*) AS cnt,
                    SUM(CASE WHEN source = 'mcp' THEN 1 ELSE 0 END) AS mcp_cnt,
                    SUM(CASE WHEN source = 'cli' THEN 1 ELSE 0 END) AS cli_cnt
                FROM metric_events
                {where}
                GROUP BY day
                ORDER BY day DESC
                LIMIT 14
                """,
                params,
            ).fetchall()

            return {
                "total_events": int(row[0] or 0) if row else 0,
                "mcp_events": int(row[1] or 0) if row else 0,
                "cli_events": int(row[2] or 0) if row else 0,
                "error_events": int(row[3] or 0) if row else 0,
                "avg_duration_ms": round(float(row[4] or 0.0), 2) if row else 0.0,
                "p95_duration_ms": round(float(row[5] or 0.0), 2) if row else 0.0,
                "total_tokens": int(row[6] or 0) if row else 0,
                "total_gated": int(row[7] or 0) if row else 0,
                "unique_capabilities": int(cap_row[0] or 0) if cap_row else 0,
                "unique_repos": int(row[8] or 0) if row else 0,
                "daily_trend": [
                    {
                        "day": str(r[0]),
                        "total": int(r[1] or 0),
                        "mcp": int(r[2] or 0),
                        "cli": int(r[3] or 0),
                    }
                    for r in reversed(trend_rows)
                ],
            }
        finally:
            conn.close()

    def query_top_capabilities(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return []
        conn = self._open_for_query()
        try:
            where_e, params_e = self._build_where(days=days, repo_id=repo_id, alias="e")
            rows = conn.execute(
                f"""
                SELECT
                    ci.capability_id,
                    ci.cap_type,
                    ci.cap_name,
                    ci.scope,
                    SUM(CASE WHEN ci.role = 'matched' THEN 1 ELSE 0 END) AS matched,
                    SUM(CASE WHEN ci.role = 'loaded' THEN 1 ELSE 0 END) AS loaded,
                    SUM(CASE WHEN ci.role = 'dependency' THEN 1 ELSE 0 END) AS dependency,
                    SUM(CASE WHEN ci.role = 'gated' THEN 1 ELSE 0 END) AS gated,
                    SUM(CASE WHEN ci.role = 'mutated' THEN 1 ELSE 0 END) AS mutated,
                    COUNT(*) AS total,
                    COALESCE(AVG(ci.score), 0.0) AS avg_score
                FROM capability_invocations ci
                JOIN metric_events e ON e.event_id = ci.event_id
                {where_e}
                GROUP BY ci.capability_id, ci.cap_type, ci.cap_name, ci.scope
                ORDER BY total DESC, ci.capability_id ASC
                LIMIT ?
                """,
                [*params_e, limit],
            ).fetchall()
            return [
                {
                    "capability_id": str(r[0]),
                    "cap_type": str(r[1]),
                    "cap_name": str(r[2]),
                    "scope": str(r[3]),
                    "matched": int(r[4] or 0),
                    "loaded": int(r[5] or 0),
                    "dependency": int(r[6] or 0),
                    "gated": int(r[7] or 0),
                    "mutated": int(r[8] or 0),
                    "total": int(r[9] or 0),
                    "avg_score": round(float(r[10] or 0.0), 4),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def query_queries(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return []
        conn = self._open_for_query()
        try:
            where, params = self._build_where(days=days, repo_id=repo_id)
            extra = "query_text IS NOT NULL AND query_text <> ''"
            clause = f"{where} AND {extra}" if where else f"WHERE {extra}"
            rows = conn.execute(
                f"""
                SELECT
                    query_text,
                    tool_or_cmd,
                    COUNT(*) AS runs,
                    COALESCE(AVG(result_count), 0.0) AS avg_results,
                    COALESCE(SUM(gated_count), 0) AS total_gated,
                    COALESCE(AVG(duration_ms), 0.0) AS avg_ms,
                    SUM(CASE WHEN result_count > 0 THEN 1 ELSE 0 END) AS hits,
                    MAX(ts)::VARCHAR AS last_ts
                FROM metric_events
                {clause}
                GROUP BY query_text, tool_or_cmd
                ORDER BY runs DESC, last_ts DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return [
                {
                    "query_text": str(r[0]),
                    "tool_or_cmd": str(r[1]),
                    "runs": int(r[2] or 0),
                    "avg_results": round(float(r[3] or 0.0), 2),
                    "total_gated": int(r[4] or 0),
                    "avg_ms": round(float(r[5] or 0.0), 2),
                    "hit_rate": round((int(r[6] or 0) / max(1, int(r[2] or 0))) * 100.0, 1),
                    "last_ts": str(r[7] or ""),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def query_tools_cli(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return []
        conn = self._open_for_query()
        try:
            where, params = self._build_where(days=days, repo_id=repo_id)
            rows = conn.execute(
                f"""
                SELECT
                    source,
                    tool_or_cmd,
                    COALESCE(action, '') AS act,
                    COUNT(*) AS count,
                    COALESCE(AVG(duration_ms), 0.0) AS avg_ms,
                    COALESCE(QUANTILE_CONT(duration_ms, 0.95), 0.0) AS p95_ms,
                    SUM(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END) AS errors,
                    COALESCE(SUM(est_tokens), 0) AS total_tokens
                FROM metric_events
                {where}
                GROUP BY source, tool_or_cmd, act
                ORDER BY count DESC, source ASC, tool_or_cmd ASC
                """,
                params,
            ).fetchall()
            return [
                {
                    "source": str(r[0]),
                    "tool_or_cmd": str(r[1]),
                    "action": str(r[2]),
                    "count": int(r[3] or 0),
                    "avg_ms": round(float(r[4] or 0.0), 2),
                    "p95_ms": round(float(r[5] or 0.0), 2),
                    "errors": int(r[6] or 0),
                    "total_tokens": int(r[7] or 0),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def query_recent_events(
        self,
        *,
        days: int | None = None,
        repo_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or (not self.db_path.is_file() and self._count_spool() == 0):
            return []
        conn = self._open_for_query()
        try:
            where_e, params_e = self._build_where(days=days, repo_id=repo_id, alias="e")
            rows = conn.execute(
                f"""
                SELECT
                    e.event_id,
                    e.ts::VARCHAR,
                    e.session_id,
                    e.repo_id,
                    e.source,
                    e.tool_or_cmd,
                    COALESCE(e.action, ''),
                    COALESCE(e.phase, ''),
                    COALESCE(e.query_text, ''),
                    e.result_count,
                    e.gated_count,
                    e.est_tokens,
                    e.duration_ms,
                    e.status,
                    COALESCE(e.error_code, ''),
                    COUNT(ci.capability_id) AS cap_count
                FROM metric_events e
                LEFT JOIN capability_invocations ci ON ci.event_id = e.event_id
                {where_e}
                GROUP BY
                    e.event_id, e.ts, e.session_id, e.repo_id, e.source,
                    e.tool_or_cmd, e.action, e.phase, e.query_text,
                    e.result_count, e.gated_count, e.est_tokens,
                    e.duration_ms, e.status, e.error_code
                ORDER BY e.ts DESC
                LIMIT ?
                """,
                [*params_e, limit],
            ).fetchall()
            return [
                {
                    "event_id": str(r[0]),
                    "ts": str(r[1]),
                    "session_id": str(r[2]),
                    "repo_id": str(r[3]),
                    "source": str(r[4]),
                    "tool_or_cmd": str(r[5]),
                    "action": str(r[6]),
                    "phase": str(r[7]),
                    "query_text": str(r[8]),
                    "result_count": int(r[9] or 0),
                    "gated_count": int(r[10] or 0),
                    "est_tokens": int(r[11] or 0),
                    "duration_ms": round(float(r[12] or 0.0), 2),
                    "status": str(r[13]),
                    "error_code": str(r[14]),
                    "cap_count": int(r[15] or 0),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def get_event_detail(self, event_id: str) -> dict[str, Any] | None:
        if not is_duckdb_available() or not self.db_path.is_file():
            return None
        conn = self._open_for_query()
        try:
            row = conn.execute(
                """
                SELECT
                    event_id, ts::VARCHAR, session_id, repo_id, source,
                    tool_or_cmd, action, phase, query_text, result_count,
                    gated_count, est_tokens, duration_ms, status, error_code,
                    metadata_json
                FROM metric_events
                WHERE event_id = ?
                """,
                [event_id],
            ).fetchone()
            if not row:
                return None
            inv_rows = conn.execute(
                """
                SELECT capability_id, cap_type, cap_name, scope, rank, score, role
                FROM capability_invocations
                WHERE event_id = ?
                ORDER BY role, COALESCE(rank, 999999), capability_id
                """,
                [event_id],
            ).fetchall()
            return {
                "event_id": str(row[0]),
                "ts": str(row[1]),
                "session_id": str(row[2]),
                "repo_id": str(row[3]),
                "source": str(row[4]),
                "tool_or_cmd": str(row[5]),
                "action": row[6],
                "phase": row[7],
                "query_text": row[8],
                "result_count": int(row[9] or 0),
                "gated_count": int(row[10] or 0),
                "est_tokens": int(row[11] or 0),
                "duration_ms": round(float(row[12] or 0.0), 2),
                "status": str(row[13]),
                "error_code": row[14],
                "metadata_json": str(row[15] or "{}"),
                "invocations": [
                    {
                        "capability_id": str(ir[0]),
                        "cap_type": str(ir[1]),
                        "cap_name": str(ir[2]),
                        "scope": str(ir[3]),
                        "rank": int(ir[4]) if ir[4] is not None else None,
                        "score": round(float(ir[5]), 4) if ir[5] is not None else None,
                        "role": str(ir[6]),
                    }
                    for ir in inv_rows
                ],
            }
        finally:
            conn.close()

    def export_events(
        self,
        *,
        fmt: str = "json",
        days: int | None = None,
        repo_id: str | None = None,
        limit: int = 10_000,
    ) -> str:
        events = self.query_recent_events(days=days, repo_id=repo_id, limit=limit)
        if fmt.lower() == "csv":
            buf = io.StringIO()
            fieldnames = [
                "event_id",
                "ts",
                "session_id",
                "repo_id",
                "source",
                "tool_or_cmd",
                "action",
                "phase",
                "query_text",
                "result_count",
                "gated_count",
                "est_tokens",
                "duration_ms",
                "status",
                "error_code",
                "cap_count",
            ]
            writer = csv.DictWriter(buf, fieldnames=fieldnames)
            writer.writeheader()
            for ev in events:
                writer.writerow(ev)
            return buf.getvalue()
        return json.dumps(events, indent=2)


def record_event(
    *,
    source: str,
    tool_or_cmd: str,
    session_id: str | None = None,
    repo_id: str = "",
    action: str | None = None,
    phase: str | None = None,
    query_text: str | None = None,
    result_count: int = 0,
    gated_count: int = 0,
    est_tokens: int = 0,
    duration_ms: float = 0.0,
    status: str = "ok",
    error_code: str | None = None,
    metadata: dict[str, Any] | None = None,
    invocations: list[tuple[str, str, int | None, float | None]] | None = None,
    metrics_db: Path | None = None,
) -> str:
    """Fail-open helper to record a metric event if DuckDB and metrics are enabled."""
    try:
        cfg = load_config(metrics_db=metrics_db)
        if not cfg.metrics_enabled or not is_duckdb_available():
            return "disabled"
        sid = session_id or (get_process_session_id() if source == "mcp" else new_invocation_id())
        ev = MetricEvent(
            source=source,
            tool_or_cmd=tool_or_cmd,
            session_id=sid,
            repo_id=repo_id,
            action=action,
            phase=phase,
            query_text=query_text,
            result_count=result_count,
            gated_count=gated_count,
            est_tokens=est_tokens,
            duration_ms=duration_ms,
            status=status,
            error_code=error_code,
            metadata=metadata or {},
        )
        if invocations:
            ev.invocations = [
                build_invocation(ev.event_id, cap_id, role, rank=rank, score=score)
                for cap_id, role, rank, score in invocations
            ]
        store = MetricsStore(
            cfg.metrics_db,
            spool_path=cfg.metrics_spool,
            retention_days=cfg.metrics_retention_days,
        )
        return store.record(ev)
    except Exception:
        return "error"
