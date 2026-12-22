"""SQLite WAL connection manager, migration runner, and retention maintenance."""

from __future__ import annotations

import hashlib
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
MAX_INLINE_OUTPUT_BYTES = 64 * 1024
EVENTS_MAX_ROWS = 50_000
EVENTS_FLOOR_ROWS = 5_000
EVENTS_MAX_DAYS = 14


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class MigrationIntegrityError(RuntimeError):
    """Raised when an already-applied migration file checksum no longer matches."""


def _apply_common_pragmas(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA cache_size = -16000;")


def spill_large_output(
    artifacts_dir: Path,
    text: str,
    prefix: str = "output",
) -> tuple[str, str | None]:
    """Keep up to 64 KiB inline; spill larger text to artifacts_dir."""
    encoded = text.encode("utf-8")
    if len(encoded) <= MAX_INLINE_OUTPUT_BYTES:
        return text, None
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}-{uuid.uuid4().hex}.log"
    (artifacts_dir / filename).write_bytes(encoded)
    truncated = encoded[:MAX_INLINE_OUTPUT_BYTES].decode("utf-8", errors="ignore")
    return truncated, filename


class DatabaseManager:
    """Single serialized writer + bounded read-only pool over SQLite WAL."""

    def __init__(
        self,
        db_path: Path,
        backups_dir: Path | None = None,
        artifacts_dir: Path | None = None,
        read_pool_size: int = 4,
    ) -> None:
        self.db_path = db_path
        self.backups_dir = backups_dir or (db_path.parent / "backups")
        self.artifacts_dir = artifacts_dir or (db_path.parent / "artifacts")
        self._write_lock = threading.Lock()
        self._read_lock = threading.Lock()
        self._read_pool_size = max(1, read_pool_size)
        self._writer: sqlite3.Connection | None = None
        self._readers: list[sqlite3.Connection] = []
        self._closed = False

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        writer = sqlite3.connect(
            self.db_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        writer.row_factory = sqlite3.Row
        writer.execute("PRAGMA journal_mode = WAL;")
        writer.execute("PRAGMA auto_vacuum = INCREMENTAL;")
        writer.execute("PRAGMA wal_autocheckpoint = 1000;")
        _apply_common_pragmas(writer)
        self._writer = writer
        self._run_migrations(writer)
        # Expire any lingering pending approvals from a previous crash
        with self.write_tx() as conn:
            conn.execute(
                "UPDATE approvals SET status = 'expired', decided_at = ? WHERE status = 'pending'",
                (utc_now_iso(),),
            )
        # Open bounded read-only pool
        for _ in range(self._read_pool_size):
            reader = sqlite3.connect(
                f"file:{self.db_path.as_posix()}?mode=ro",
                uri=True,
                timeout=5.0,
                check_same_thread=False,
            )
            reader.row_factory = sqlite3.Row
            _apply_common_pragmas(reader)
            reader.execute("PRAGMA query_only = ON;")
            self._readers.append(reader)

    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              version     INTEGER PRIMARY KEY,
              name        TEXT NOT NULL,
              checksum    TEXT NOT NULL,
              applied_at  TEXT NOT NULL
            ) STRICT;
            """
        )
        existing_rows = conn.execute(
            "SELECT version, name, checksum FROM schema_migrations ORDER BY version ASC"
        ).fetchall()
        applied = {int(r["version"]): (str(r["name"]), str(r["checksum"])) for r in existing_rows}

        files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        pending: list[tuple[int, str, str, str]] = []
        for sql_file in files:
            prefix = sql_file.stem.split("_", 1)[0]
            version = int(prefix)
            content = sql_file.read_text(encoding="utf-8")
            checksum = hashlib.sha256(content.encode("utf-8")).hexdigest()
            if version in applied:
                _, stored_checksum = applied[version]
                if stored_checksum != checksum:
                    raise MigrationIntegrityError(
                        f"Migration {sql_file.name} checksum mismatch: "
                        f"expected {stored_checksum}, got {checksum}"
                    )
            else:
                pending.append((version, sql_file.name, checksum, content))

        if not pending:
            return

        if applied:
            self._backup_before_migration(conn, max(applied))

        for version, name, checksum, content in pending:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                # executescript commits implicitly in sqlite3; execute statements individually
                for statement in _split_sql_statements(content):
                    conn.execute(statement)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, checksum, applied_at) "
                    "VALUES (?, ?, ?, ?)",
                    (version, name, checksum, utc_now_iso()),
                )
                conn.execute(f"PRAGMA user_version = {version};")
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

    def _backup_before_migration(self, conn: sqlite3.Connection, current_version: int) -> None:
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_path = self.backups_dir / f"buddhi-v{current_version}-{stamp}.db"
        target = sqlite3.connect(backup_path)
        try:
            conn.backup(target)
        finally:
            target.close()
        backups = sorted(self.backups_dir.glob("buddhi-v*.db"))
        for old in backups[:-3]:
            old.unlink(missing_ok=True)

    @contextmanager
    def write_tx(self) -> Iterator[sqlite3.Connection]:
        """Serialize writes in a single BEGIN IMMEDIATE transaction."""
        if self._writer is None or self._closed:
            raise RuntimeError("DatabaseManager is not initialized or already closed")
        with self._write_lock:
            self._writer.execute("BEGIN IMMEDIATE;")
            try:
                yield self._writer
                self._writer.execute("COMMIT;")
            except Exception:
                self._writer.execute("ROLLBACK;")
                raise

    @contextmanager
    def read_conn(self) -> Iterator[sqlite3.Connection]:
        """Borrow a read-only SQLite connection from the bounded pool."""
        if self._closed or not self._readers:
            if self._writer is not None and not self._closed:
                with self._write_lock:
                    yield self._writer
                return
            raise RuntimeError("DatabaseManager is not initialized or already closed")
        with self._read_lock:
            conn = self._readers.pop()
        try:
            yield conn
        finally:
            with self._read_lock:
                self._readers.append(conn)

    def prune_events(
        self,
        max_rows: int = EVENTS_MAX_ROWS,
        floor_rows: int = EVENTS_FLOOR_ROWS,
        max_days: int = EVENTS_MAX_DAYS,
    ) -> int:
        """Delete aged durable events while keeping at least floor_rows."""
        cutoff = (datetime.now(UTC) - timedelta(days=max_days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        deleted = 0
        with self.write_tx() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])
            if total <= floor_rows:
                return 0
            # Delete older than max_days while keeping floor_rows
            excess = max(0, total - floor_rows)
            cur = conn.execute(
                """
                DELETE FROM events
                WHERE seq IN (
                    SELECT seq FROM events WHERE created_at < ? ORDER BY seq ASC LIMIT ?
                )
                """,
                (cutoff, excess),
            )
            deleted += cur.rowcount
            total -= cur.rowcount
            if total > max_rows:
                cur = conn.execute(
                    """
                    DELETE FROM events
                    WHERE seq IN (
                        SELECT seq FROM events ORDER BY seq ASC LIMIT ?
                    )
                    """,
                    (total - max_rows,),
                )
                deleted += cur.rowcount
            if deleted > 0:
                conn.execute("PRAGMA incremental_vacuum(200);")
                conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
        return deleted

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        with self._read_lock:
            for reader in self._readers:
                reader.close()
            self._readers.clear()
        if self._writer is not None:
            with self._write_lock:
                try:
                    self._writer.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                    self._writer.execute("PRAGMA optimize;")
                except sqlite3.Error:
                    pass
                self._writer.close()
            self._writer = None


def _split_sql_statements(sql: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buffer).strip()
            if stmt:
                statements.append(stmt)
            buffer.clear()
    remainder = "\n".join(buffer).strip()
    if remainder:
        statements.append(remainder)
    return statements
