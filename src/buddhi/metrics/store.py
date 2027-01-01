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
from buddhi.metrics.models import MetricEvent, is_duckdb_available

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
    query_text VARCHAR,
    result_count INTEGER NOT NULL DEFAULT 0,
    est_tokens INTEGER NOT NULL DEFAULT 0,
    duration_ms DOUBLE NOT NULL DEFAULT 0.0,
    status VARCHAR NOT NULL DEFAULT 'ok',
    error_code VARCHAR,
    metadata_json VARCHAR NOT NULL DEFAULT '{}',
    scorer_backend VARCHAR,
    tokens_returned INTEGER NOT NULL DEFAULT 0,
    baseline_raw_tokens INTEGER NOT NULL DEFAULT 0,
    tokens_saved INTEGER NOT NULL DEFAULT 0,
    hook_type VARCHAR
);

CREATE INDEX IF NOT EXISTS idx_metric_events_ts ON metric_events (ts);
CREATE INDEX IF NOT EXISTS idx_metric_events_repo ON metric_events (repo_id);
CREATE INDEX IF NOT EXISTS idx_metric_events_source_tool ON metric_events (source, tool_or_cmd);
"""

_MIGRATION_SQL = (
    "ALTER TABLE metric_events ADD COLUMN IF NOT EXISTS scorer_backend VARCHAR",
    "ALTER TABLE metric_events ADD COLUMN IF NOT EXISTS tokens_returned INTEGER DEFAULT 0",
    "ALTER TABLE metric_events ADD COLUMN IF NOT EXISTS baseline_raw_tokens INTEGER DEFAULT 0",
    "ALTER TABLE metric_events ADD COLUMN IF NOT EXISTS tokens_saved INTEGER DEFAULT 0",
    "ALTER TABLE metric_events ADD COLUMN IF NOT EXISTS hook_type VARCHAR",
)


def get_process_session_id() -> str:
    """Return a stable session ID for the current MCP server process."""
    return _PROCESS_SESSION_ID


def new_invocation_id() -> str:
    """Return a fresh session ID for a single CLI invocation."""
    return uuid.uuid4().hex[:16]


def _is_lock_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return (
        "could not set lock" in msg
        or "conflicting lock" in msg
        or "lock is held" in msg
        or "resource temporarily unavailable" in msg
        or "being used by another process" in msg
    )


def _cutoff_iso(days: int | None) -> str | None:
    if days is None or days <= 0:
        return None
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


class MetricsStore:
    """Lock-resilient DuckDB store for CLI and MCP tool invocation metrics."""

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
        self.max_retries = max_retries

    def _connect_with_retry(self, *, read_only: bool = False) -> Any:
        import duckdb

        if not read_only:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                conn = duckdb.connect(str(self.db_path), read_only=read_only)
                if not read_only:
                    try:
                        conn.execute(_SCHEMA_SQL)
                        for stmt in _MIGRATION_SQL:
                            conn.execute(stmt)
                    except Exception:
                        conn.close()
                        raise
                return conn
            except Exception as exc:
                last_exc = exc
                if not _is_lock_error(exc) or attempt + 1 >= self.max_retries:
                    raise
                time.sleep(0.05 * (attempt + 1) + random.uniform(0.0, 0.04))
        assert last_exc is not None
        raise last_exc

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
                return sum(1 for ln in fh if ln.strip())
        except OSError:
            return 0

    def _read_and_claim_spool(self) -> tuple[list[MetricEvent], Path | None]:
        if not self.spool_path.is_file():
            return [], None
        claimed = self.spool_path.with_name(
            f"{self.spool_path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.draining"
        )
        try:
            os.replace(self.spool_path, claimed)
        except OSError:
            return [], None
        events: list[MetricEvent] = []
        try:
            with claimed.open("r", encoding="utf-8") as fh:
                for line in fh:
                    stripped = line.strip()
                    if not stripped:
                        continue
                    try:
                        raw = json.loads(stripped)
                        if isinstance(raw, dict):
                            events.append(MetricEvent.from_dict(raw))
                    except json.JSONDecodeError:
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
                ev.query_text,
                ev.result_count,
                ev.est_tokens,
                ev.duration_ms,
                ev.status,
                ev.error_code,
                ev.metadata_json,
                ev.scorer_backend,
                ev.tokens_returned,
                ev.baseline_raw_tokens,
                ev.tokens_saved,
                ev.hook_type,
            )
            for ev in events
        ]
        conn.execute("BEGIN TRANSACTION")
        try:
            conn.executemany(
                """
                INSERT INTO metric_events (
                    event_id, ts, session_id, repo_id, source, tool_or_cmd, action,
                    query_text, result_count, est_tokens, duration_ms, status,
                    error_code, metadata_json, scorer_backend, tokens_returned,
                    baseline_raw_tokens, tokens_saved, hook_type
                ) VALUES (?, CAST(? AS TIMESTAMPTZ), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (event_id) DO NOTHING
                """,
                event_rows,
            )
            conn.execute("COMMIT")
            return len(events)
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def _apply_retention(self, conn: Any, days: int | None) -> int:
        cutoff = _cutoff_iso(days)
        if cutoff is None:
            return 0
        row = conn.execute(
            "SELECT COUNT(*) FROM metric_events WHERE ts < CAST(? AS TIMESTAMPTZ)",
            [cutoff],
        ).fetchone()
        count = int(row[0]) if row else 0
        if count > 0:
            conn.execute(
                "DELETE FROM metric_events WHERE ts < CAST(? AS TIMESTAMPTZ)",
                [cutoff],
            )
        return count

    def record(self, event: MetricEvent) -> str:
        """Record an event to DuckDB, falling back to JSONL spool on lock contention."""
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
            spooled, claimed = self._read_and_claim_spool()
            try:
                self._insert_events(conn, [*spooled, event])
            except Exception:
                if claimed is not None and claimed.is_file():
                    try:
                        with claimed.open("r", encoding="utf-8") as src:
                            content = src.read()
                        with self.spool_path.open("a", encoding="utf-8") as dst:
                            dst.write(content)
                        claimed.unlink(missing_ok=True)
                    except OSError:
                        pass
                raise
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            if self.retention_days:
                self._apply_retention(conn, self.retention_days)
            return "db"
        finally:
            conn.close()

    def flush_spool(self) -> int:
        """Drain pending spooled events into DuckDB."""
        if not is_duckdb_available() or not self.spool_path.is_file():
            return 0
        spooled, claimed = self._read_and_claim_spool()
        if not spooled:
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            return 0
        conn = self._connect_with_retry(read_only=False)
        try:
            inserted = self._insert_events(conn, spooled)
            if claimed is not None:
                claimed.unlink(missing_ok=True)
            return inserted
        finally:
            conn.close()

    def prune(self, days: int) -> int:
        """Delete metric events older than `days` days."""
        if not is_duckdb_available() or not self.db_path.is_file():
            return 0
        conn = self._connect_with_retry(read_only=False)
        try:
            return self._apply_retention(conn, days)
        finally:
            conn.close()

    def status(self) -> dict[str, Any]:
        """Return metrics store path, availability, row counts, and spool backlog."""
        available = is_duckdb_available()
        info: dict[str, Any] = {
            "db_path": str(self.db_path),
            "spool_path": str(self.spool_path),
            "duckdb_available": available,
            "db_exists": self.db_path.is_file(),
            "events": 0,
            "spool_pending": self._count_spool(),
        }
        if not available or not self.db_path.is_file():
            return info
        try:
            conn = self._connect_with_retry(read_only=True)
        except Exception:
            return info
        try:
            row = conn.execute("SELECT COUNT(*) FROM metric_events").fetchone()
            info["events"] = int(row[0]) if row else 0
            return info
        except Exception:
            return info
        finally:
            conn.close()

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
        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return where_sql, params

    def _open_for_query(self) -> Any:
        if self.spool_path.is_file():
            try:
                self.flush_spool()
            except Exception:
                pass
        return self._connect_with_retry(read_only=True)

    def list_repos(self) -> list[str]:
        if not is_duckdb_available() or not self.db_path.is_file():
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
        days: int | None = 30,
        repo_id: str | None = None,
    ) -> dict[str, Any]:
        empty: dict[str, Any] = {
            "total_events": 0,
            "mcp_events": 0,
            "cli_events": 0,
            "error_events": 0,
            "avg_duration_ms": 0.0,
            "p95_duration_ms": 0.0,
            "total_tokens": 0,
            "total_tokens_saved": 0,
            "total_baseline_tokens": 0,
            "token_reduction_pct": 0.0,
            "hook_interceptions": 0,
            "top_communities": [],
            "scorer_breakdown": [],
            "unique_repos": 0,
            "daily_trend": [],
        }
        if not is_duckdb_available() or not self.db_path.is_file():
            return empty
        where_sql, params = self._build_where(days=days, repo_id=repo_id)
        conn = self._open_for_query()
        try:
            row = conn.execute(
                f"""
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN source = 'mcp' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN source = 'cli' THEN 1 ELSE 0 END),
                    SUM(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END),
                    AVG(duration_ms),
                    QUANTILE_CONT(duration_ms, 0.95),
                    SUM(est_tokens),
                    COUNT(DISTINCT NULLIF(repo_id, '')),
                    SUM(CASE WHEN source = 'hook' THEN 1 ELSE 0 END)
                FROM metric_events
                {where_sql}
                """,
                params,
            ).fetchone()
            # Safely query v3 token-saving columns (fallback if legacy table lacks them)
            saved_total = 0
            baseline_total = 0
            top_comms: list[dict[str, Any]] = []
            try:
                srow = conn.execute(
                    f"""
                    SELECT
                        COALESCE(SUM(tokens_saved), 0),
                        COALESCE(SUM(baseline_raw_tokens), 0)
                    FROM metric_events
                    {where_sql}
                    """,
                    params,
                ).fetchone()
                if srow:
                    saved_total = int(srow[0] or 0)
                    baseline_total = int(srow[1] or 0)
            except Exception:
                pass
            try:
                meta_rows = conn.execute(
                    f"""
                    SELECT metadata_json
                    FROM metric_events
                    {where_sql}
                    ORDER BY ts DESC
                    LIMIT 500
                    """,
                    params,
                ).fetchall()
                comm_counts: dict[str, int] = {}
                for (mjson,) in meta_rows:
                    if not mjson or mjson == "{}":
                        continue
                    try:
                        md = json.loads(str(mjson))
                    except (ValueError, TypeError):
                        continue
                    for cid in (md.get("community_ids") or []):
                        key = str(cid)
                        comm_counts[key] = comm_counts.get(key, 0) + 1
                top_comms = [
                    {"community_id": k, "hits": v}
                    for k, v in sorted(comm_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
                ]
            except Exception:
                pass
            scorer_breakdown: list[dict[str, Any]] = []
            try:
                sb_where = (
                    f"{where_sql} AND scorer_backend IS NOT NULL AND scorer_backend <> ''"
                    if where_sql
                    else " WHERE scorer_backend IS NOT NULL AND scorer_backend <> ''"
                )
                sb_rows = conn.execute(
                    f"""
                    SELECT
                        scorer_backend,
                        COUNT(*) AS cnt,
                        AVG(duration_ms) AS avg_ms
                    FROM metric_events
                    {sb_where}
                    GROUP BY 1
                    ORDER BY cnt DESC
                    """,
                    params,
                ).fetchall()
                scorer_breakdown = [
                    {
                        "backend": str(r[0]),
                        "count": int(r[1] or 0),
                        "avg_ms": float(r[2] or 0.0),
                    }
                    for r in sb_rows
                ]
            except Exception:
                pass
            trend_rows = conn.execute(
                f"""
                SELECT
                    STRFTIME(ts, '%Y-%m-%d') AS day,
                    COUNT(*) AS total,
                    SUM(CASE WHEN source = 'mcp' THEN 1 ELSE 0 END) AS mcp,
                    SUM(CASE WHEN source = 'cli' THEN 1 ELSE 0 END) AS cli
                FROM metric_events
                {where_sql}
                GROUP BY 1
                ORDER BY 1 DESC
                LIMIT 14
                """,
                params,
            ).fetchall()
            if not row:
                return empty
            reduction_pct = (
                round((saved_total / baseline_total) * 100.0, 1) if baseline_total > 0 else 0.0
            )
            return {
                "total_events": int(row[0] or 0),
                "mcp_events": int(row[1] or 0),
                "cli_events": int(row[2] or 0),
                "error_events": int(row[3] or 0),
                "avg_duration_ms": float(row[4] or 0.0),
                "p95_duration_ms": float(row[5] or 0.0),
                "total_tokens": int(row[6] or 0),
                "total_tokens_saved": saved_total,
                "total_baseline_tokens": baseline_total,
                "token_reduction_pct": reduction_pct,
                "hook_interceptions": int(row[8] or 0),
                "top_communities": top_comms,
                "scorer_breakdown": scorer_breakdown,
                "unique_repos": int(row[7] or 0),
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

    def query_queries(
        self,
        *,
        days: int | None = 30,
        repo_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or not self.db_path.is_file():
            return []
        where_sql, params = self._build_where(days=days, repo_id=repo_id)
        if where_sql:
            where_sql += " AND query_text IS NOT NULL AND query_text <> ''"
        else:
            where_sql = " WHERE query_text IS NOT NULL AND query_text <> ''"
        conn = self._open_for_query()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    query_text,
                    tool_or_cmd,
                    COUNT(*) AS runs,
                    AVG(result_count) AS avg_results,
                    AVG(CASE WHEN result_count > 0 THEN 100.0 ELSE 0.0 END) AS hit_rate,
                    AVG(duration_ms) AS avg_ms,
                    MAX(CAST(ts AS VARCHAR)) AS last_ts
                FROM metric_events
                {where_sql}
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
                    "avg_results": float(r[3] or 0.0),
                    "hit_rate": float(r[4] or 0.0),
                    "avg_ms": float(r[5] or 0.0),
                    "last_ts": str(r[6] or ""),
                }
                for r in rows
            ]
        finally:
            conn.close()

    def query_tools_cli(
        self,
        *,
        days: int | None = 30,
        repo_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or not self.db_path.is_file():
            return []
        where_sql, params = self._build_where(days=days, repo_id=repo_id)
        conn = self._open_for_query()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    source,
                    tool_or_cmd,
                    action,
                    COUNT(*) AS cnt,
                    AVG(duration_ms) AS avg_ms,
                    QUANTILE_CONT(duration_ms, 0.95) AS p95_ms,
                    SUM(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END) AS errors,
                    SUM(est_tokens) AS total_tokens
                FROM metric_events
                {where_sql}
                GROUP BY source, tool_or_cmd, action
                ORDER BY cnt DESC, source ASC, tool_or_cmd ASC
                """,
                params,
            ).fetchall()
            return [
                {
                    "source": str(r[0]),
                    "tool_or_cmd": str(r[1]),
                    "action": str(r[2]) if r[2] is not None else "",
                    "count": int(r[3] or 0),
                    "avg_ms": float(r[4] or 0.0),
                    "p95_ms": float(r[5] or 0.0),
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
        days: int | None = 30,
        repo_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        if not is_duckdb_available() or not self.db_path.is_file():
            return []
        where_sql, params = self._build_where(days=days, repo_id=repo_id)
        conn = self._open_for_query()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    event_id,
                    CAST(ts AS VARCHAR) AS ts,
                    session_id,
                    repo_id,
                    source,
                    tool_or_cmd,
                    action,
                    query_text,
                    result_count,
                    est_tokens,
                    duration_ms,
                    status,
                    error_code
                FROM metric_events
                {where_sql}
                ORDER BY ts DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return [
                {
                    "event_id": str(r[0]),
                    "ts": str(r[1]),
                    "session_id": str(r[2]),
                    "repo_id": str(r[3]),
                    "source": str(r[4]),
                    "tool_or_cmd": str(r[5]),
                    "action": str(r[6]) if r[6] is not None else None,
                    "query_text": str(r[7]) if r[7] is not None else None,
                    "result_count": int(r[8] or 0),
                    "est_tokens": int(r[9] or 0),
                    "duration_ms": float(r[10] or 0.0),
                    "status": str(r[11]),
                    "error_code": str(r[12]) if r[12] is not None else None,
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
                    event_id, CAST(ts AS VARCHAR), session_id, repo_id, source,
                    tool_or_cmd, action, query_text, result_count, est_tokens,
                    duration_ms, status, error_code, metadata_json
                FROM metric_events
                WHERE event_id = ?
                """,
                [event_id],
            ).fetchone()
            if not row:
                return None
            return {
                "event_id": str(row[0]),
                "ts": str(row[1]),
                "session_id": str(row[2]),
                "repo_id": str(row[3]),
                "source": str(row[4]),
                "tool_or_cmd": str(row[5]),
                "action": str(row[6]) if row[6] is not None else None,
                "query_text": str(row[7]) if row[7] is not None else None,
                "result_count": int(row[8] or 0),
                "est_tokens": int(row[9] or 0),
                "duration_ms": float(row[10] or 0.0),
                "status": str(row[11]),
                "error_code": str(row[12]) if row[12] is not None else None,
                "metadata_json": str(row[13] or "{}"),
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
                "query_text",
                "result_count",
                "est_tokens",
                "duration_ms",
                "status",
                "error_code",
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
    query_text: str | None = None,
    result_count: int = 0,
    est_tokens: int = 0,
    duration_ms: float = 0.0,
    status: str = "ok",
    error_code: str | None = None,
    metadata: dict[str, Any] | None = None,
    scorer_backend: str | None = None,
    tokens_returned: int = 0,
    baseline_raw_tokens: int = 0,
    tokens_saved: int = 0,
    hook_type: str | None = None,
    metrics_db: Path | None = None,
) -> str:
    """Fail-open helper to record a metric event if DuckDB and metrics are enabled."""
    try:
        cfg = load_config(metrics_db=metrics_db)
        if not cfg.metrics_enabled or not is_duckdb_available():
            return "disabled"
        sid = session_id or (get_process_session_id() if source == "mcp" else new_invocation_id())
        tok_ret = tokens_returned or est_tokens
        saved = tokens_saved or max(0, baseline_raw_tokens - tok_ret)
        ev = MetricEvent(
            source=source,
            tool_or_cmd=tool_or_cmd,
            session_id=sid,
            repo_id=repo_id,
            action=action,
            query_text=query_text,
            result_count=result_count,
            est_tokens=est_tokens or tok_ret,
            duration_ms=duration_ms,
            status=status,
            error_code=error_code,
            metadata=metadata or {},
            scorer_backend=scorer_backend,
            tokens_returned=tok_ret,
            baseline_raw_tokens=baseline_raw_tokens,
            tokens_saved=saved,
            hook_type=hook_type,
        )
        store = MetricsStore(
            cfg.metrics_db,
            spool_path=cfg.metrics_spool,
            retention_days=cfg.metrics_retention_days,
        )
        return store.record(ev)
    except Exception:
        return "error"
