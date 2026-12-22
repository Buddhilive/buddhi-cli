"""Atomic SQLite WAL + ``sqlite-vec`` storage substrate (``.buddhi/core.db``)."""

from __future__ import annotations

import datetime
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from buddhi.core.errors import (
    EmbeddingDimensionMismatchError,
    SchemaMigrationError,
    SqliteVecNotInstalledError,
)

ALLOWED_EMBEDDING_DIMS = (384, 768)
DEFAULT_EMBEDDING_DIM = 768
DEFAULT_BUSY_TIMEOUT_MS = 5000

_VEC_DIM_RE = re.compile(r"FLOAT\s*\[\s*(\d+)\s*\]", re.IGNORECASE)


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _validate_embedding_dim(dim: int) -> int:
    if (
        isinstance(dim, bool)
        or not isinstance(dim, int)
        or dim not in ALLOWED_EMBEDDING_DIMS
    ):
        allowed = ", ".join(str(d) for d in ALLOWED_EMBEDDING_DIMS)
        raise ValueError(f"embedding_dim must be one of ({allowed}), got {dim!r}")
    return dim


def _load_sqlite_vec(conn: sqlite3.Connection) -> None:
    try:
        import sqlite_vec  # type: ignore[import-untyped]
    except ImportError as exc:
        raise SqliteVecNotInstalledError(
            "Optional dependency 'sqlite-vec' is not installed. "
            'Install it with: uv pip install "buddhi-ai[core]" (or pip install sqlite-vec).'
        ) from exc

    if not hasattr(conn, "enable_load_extension"):
        raise SqliteVecNotInstalledError(
            "This Python sqlite3 build does not support loadable extensions required by sqlite-vec."
        )

    conn.enable_load_extension(True)
    try:
        sqlite_vec.load(conn)
    finally:
        conn.enable_load_extension(False)


def _initial_schema_statements(embedding_dim: int) -> tuple[str, ...]:
    dim = _validate_embedding_dim(embedding_dim)
    return (
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version    INTEGER PRIMARY KEY,
            name       TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS graph_nodes (
            id                TEXT PRIMARY KEY,
            kind              TEXT NOT NULL
                              CHECK (kind IN ('file', 'code_symbol', 'tool', 'skill', 'agent', 'workflow', 'rule', 'memory_note')),
            name              TEXT NOT NULL,
            summary           TEXT NOT NULL DEFAULT '',
            payload_json      TEXT NOT NULL DEFAULT '{}',
            owner_node_id     TEXT REFERENCES graph_nodes(id) ON DELETE SET NULL,
            reliability_score REAL NOT NULL DEFAULT 1.0
                              CHECK (reliability_score >= 0.0 AND reliability_score <= 1.0),
            version           INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
            updated_at        TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS graph_edges (
            source_id TEXT NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
            target_id TEXT NOT NULL REFERENCES graph_nodes(id) ON DELETE CASCADE,
            relation  TEXT NOT NULL
                      CHECK (relation IN ('calls', 'imports', 'depends_on', 'links_to')),
            weight    REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0),
            is_valid  INTEGER NOT NULL DEFAULT 1 CHECK (is_valid IN (0, 1)),
            PRIMARY KEY (source_id, target_id, relation)
        )
        """,
        f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS node_embeddings USING vec0(
            node_id TEXT PRIMARY KEY,
            embedding FLOAT[{dim}]
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS memory_notes (
            id                   TEXT PRIMARY KEY,
            content              TEXT NOT NULL,
            context_description  TEXT NOT NULL DEFAULT '',
            keywords_json        TEXT NOT NULL DEFAULT '[]',
            tags_json            TEXT NOT NULL DEFAULT '[]',
            linked_note_ids_json TEXT NOT NULL DEFAULT '[]',
            source_type          TEXT NOT NULL CHECK (length(trim(source_type)) > 0),
            created_at           TEXT NOT NULL,
            updated_at           TEXT NOT NULL,
            superseded_by        TEXT REFERENCES memory_notes(id) ON DELETE SET NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS session_state (
            session_id         TEXT PRIMARY KEY,
            working_context    TEXT NOT NULL DEFAULT '',
            recursive_summary  TEXT NOT NULL DEFAULT '',
            active_token_count INTEGER NOT NULL DEFAULT 0 CHECK (active_token_count >= 0),
            max_token_budget   INTEGER NOT NULL DEFAULT 8000 CHECK (max_token_budget > 0),
            updated_at         TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS recall_messages (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL REFERENCES session_state(session_id) ON DELETE CASCADE,
            role        TEXT NOT NULL CHECK (role IN ('system', 'user', 'assistant', 'tool')),
            content     TEXT NOT NULL,
            token_count INTEGER NOT NULL CHECK (token_count >= 0),
            is_evicted  INTEGER NOT NULL DEFAULT 0 CHECK (is_evicted IN (0, 1)),
            created_at  TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS task_runs (
            id                 TEXT PRIMARY KEY,
            parent_source      TEXT NOT NULL,
            goal               TEXT NOT NULL,
            verify_cmd         TEXT NOT NULL,
            status             TEXT NOT NULL DEFAULT 'pending'
                               CHECK (status IN ('pending', 'running', 'paused', 'passed', 'failed', 'escalated', 'cleared')),
            attempts           INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
            max_attempts       INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
            last_diff          TEXT,
            last_error_summary TEXT,
            created_at         TEXT NOT NULL,
            completed_at       TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_graph_nodes_kind ON graph_nodes(kind)",
        "CREATE INDEX IF NOT EXISTS idx_graph_nodes_owner ON graph_nodes(owner_node_id) WHERE owner_node_id IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS idx_graph_nodes_kind_name ON graph_nodes(kind, name)",
        "CREATE INDEX IF NOT EXISTS idx_graph_edges_source_valid ON graph_edges(source_id, relation) WHERE is_valid = 1",
        "CREATE INDEX IF NOT EXISTS idx_graph_edges_target_valid ON graph_edges(target_id, relation) WHERE is_valid = 1",
        "CREATE INDEX IF NOT EXISTS idx_graph_edges_relation_valid ON graph_edges(relation) WHERE is_valid = 1",
        "CREATE INDEX IF NOT EXISTS idx_memory_notes_active ON memory_notes(source_type, updated_at DESC) WHERE superseded_by IS NULL",
        "CREATE INDEX IF NOT EXISTS idx_memory_notes_superseded ON memory_notes(superseded_by) WHERE superseded_by IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS idx_recall_messages_session_active ON recall_messages(session_id, is_evicted, id)",
        "CREATE INDEX IF NOT EXISTS idx_recall_messages_evicted ON recall_messages(is_evicted, created_at DESC) WHERE is_evicted = 1",
        "CREATE INDEX IF NOT EXISTS idx_task_runs_status_created ON task_runs(status, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_task_runs_parent_source ON task_runs(parent_source, created_at DESC)",
    )


@dataclass(frozen=True)
class CoreDBConfig:
    """Configuration for opening ``.buddhi/core.db``."""

    db_path: Path
    embedding_dim: int = DEFAULT_EMBEDDING_DIM
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS


class CoreDatabase:
    """Manages connections, WAL pragmas, ``sqlite-vec``, migrations, and transactions."""

    def __init__(
        self,
        workspace_or_db_path: Path,
        *,
        embedding_dim: int = DEFAULT_EMBEDDING_DIM,
        busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    ) -> None:
        _validate_embedding_dim(embedding_dim)
        resolved = workspace_or_db_path.resolve()
        if resolved.suffix == ".db":
            db_path = resolved
        else:
            db_path = resolved / ".buddhi" / "core.db"

        self.config = CoreDBConfig(
            db_path=db_path,
            embedding_dim=embedding_dim,
            busy_timeout_ms=busy_timeout_ms,
        )
        self.db_path = db_path
        self.embedding_dim = embedding_dim
        self._lock = threading.RLock()
        self._tx_depth = 0
        self._closed = False

        db_path.parent.mkdir(parents=True, exist_ok=True)
        timeout_sec = max(1.0, busy_timeout_ms / 1000.0)
        conn = sqlite3.connect(
            str(db_path),
            timeout=timeout_sec,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        self.conn = conn

        try:
            self._configure_connection()
            _load_sqlite_vec(self.conn)
            self._initialize_schema()
        except Exception:
            self.close()
            raise

    def _configure_connection(self) -> None:
        timeout_ms = int(self.config.busy_timeout_ms)
        self.conn.execute(f"PRAGMA busy_timeout = {timeout_ms}")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = NORMAL")
        self.conn.execute("PRAGMA foreign_keys = ON")

    def _check_existing_embedding_dim(self) -> None:
        row = self.conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'node_embeddings'"
        ).fetchone()
        if row is None or not row[0]:
            return
        match = _VEC_DIM_RE.search(str(row[0]))
        if match is None:
            return
        existing_dim = int(match.group(1))
        if existing_dim != self.embedding_dim:
            raise EmbeddingDimensionMismatchError(
                f"Existing node_embeddings table in {self.db_path} has dimension "
                f"{existing_dim}, expected {self.embedding_dim}."
            )

    def _initialize_schema(self) -> None:
        self._check_existing_embedding_dim()
        try:
            with self.transaction() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version    INTEGER PRIMARY KEY,
                        name       TEXT NOT NULL,
                        applied_at TEXT NOT NULL
                    )
                    """
                )
                applied = {
                    int(r[0])
                    for r in conn.execute(
                        "SELECT version FROM schema_migrations"
                    ).fetchall()
                }
                if 1 not in applied:
                    for stmt in _initial_schema_statements(self.embedding_dim):
                        conn.execute(stmt)
                    now = _utc_now_iso()
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) "
                        "VALUES (?, ?, ?)",
                        (1, "initial_core_schema", now),
                    )
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) "
                        "VALUES (?, ?, ?)",
                        (2, "add_rule_kind_and_goal_states", now),
                    )
                elif 2 not in applied:
                    self._apply_migration_v2(conn)
        except (sqlite3.Error, ValueError) as exc:
            raise SchemaMigrationError(
                f"Failed migrating core database {self.db_path}: {exc}"
            ) from exc

    def _apply_migration_v2(self, conn: sqlite3.Connection) -> None:
        """Rebuild ``graph_nodes`` (add ``rule``) and ``task_runs`` (add ``paused``/``cleared``)."""
        # SQLite requires PRAGMA foreign_keys = OFF outside active transactions to
        # rebuild tables referenced by FKs without triggering cascades.
        in_tx = self._tx_depth > 0
        if in_tx:
            self.conn.execute("COMMIT")
            self._tx_depth -= 1
        self.conn.execute("PRAGMA foreign_keys = OFF")
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            self.conn.execute(
                """
                CREATE TABLE graph_nodes_v2 (
                    id                TEXT PRIMARY KEY,
                    kind              TEXT NOT NULL
                                      CHECK (kind IN ('file', 'code_symbol', 'tool', 'skill', 'agent', 'workflow', 'rule', 'memory_note')),
                    name              TEXT NOT NULL,
                    summary           TEXT NOT NULL DEFAULT '',
                    payload_json      TEXT NOT NULL DEFAULT '{}',
                    owner_node_id     TEXT REFERENCES graph_nodes_v2(id) ON DELETE SET NULL,
                    reliability_score REAL NOT NULL DEFAULT 1.0
                                      CHECK (reliability_score >= 0.0 AND reliability_score <= 1.0),
                    version           INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
                    updated_at        TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                INSERT INTO graph_nodes_v2 (
                    id, kind, name, summary, payload_json, owner_node_id,
                    reliability_score, version, updated_at
                )
                SELECT
                    id, kind, name, summary, payload_json, owner_node_id,
                    reliability_score, version, updated_at
                FROM graph_nodes
                """
            )
            self.conn.execute("DROP TABLE graph_nodes")
            self.conn.execute("ALTER TABLE graph_nodes_v2 RENAME TO graph_nodes")
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_graph_nodes_kind ON graph_nodes(kind)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_graph_nodes_owner ON graph_nodes(owner_node_id) WHERE owner_node_id IS NOT NULL"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_graph_nodes_kind_name ON graph_nodes(kind, name)"
            )

            self.conn.execute(
                """
                CREATE TABLE task_runs_v2 (
                    id                 TEXT PRIMARY KEY,
                    parent_source      TEXT NOT NULL,
                    goal               TEXT NOT NULL,
                    verify_cmd         TEXT NOT NULL,
                    status             TEXT NOT NULL DEFAULT 'pending'
                                       CHECK (status IN ('pending', 'running', 'paused', 'passed', 'failed', 'escalated', 'cleared')),
                    attempts           INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                    max_attempts       INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
                    last_diff          TEXT,
                    last_error_summary TEXT,
                    created_at         TEXT NOT NULL,
                    completed_at       TEXT
                )
                """
            )
            self.conn.execute(
                """
                INSERT INTO task_runs_v2 (
                    id, parent_source, goal, verify_cmd, status,
                    attempts, max_attempts, last_diff, last_error_summary,
                    created_at, completed_at
                )
                SELECT
                    id, parent_source, goal, verify_cmd, status,
                    attempts, max_attempts, last_diff, last_error_summary,
                    created_at, completed_at
                FROM task_runs
                """
            )
            self.conn.execute("DROP TABLE task_runs")
            self.conn.execute("ALTER TABLE task_runs_v2 RENAME TO task_runs")
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_runs_status_created ON task_runs(status, created_at DESC)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_runs_parent_source ON task_runs(parent_source, created_at DESC)"
            )

            fk_violations = self.conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_violations:
                raise SchemaMigrationError(
                    f"Foreign key violations after migration v2: {fk_violations!r}"
                )

            self.conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) "
                "VALUES (?, ?, ?)",
                (2, "add_rule_kind_and_goal_states", _utc_now_iso()),
            )
            self.conn.execute("COMMIT")
        except BaseException:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            raise
        finally:
            self.conn.execute("PRAGMA foreign_keys = ON")
            if in_tx:
                self.conn.execute("BEGIN IMMEDIATE")
                self._tx_depth += 1

    @property
    def lock(self) -> threading.RLock:
        """Reentrant lock serializing concurrent thread access to the SQLite connection."""
        return self._lock

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute mutations atomically using ``BEGIN IMMEDIATE`` (nested savepoints)."""
        with self._lock:
            if self._closed:
                raise sqlite3.ProgrammingError("CoreDatabase connection is closed")

            depth = self._tx_depth
            if depth == 0:
                self.conn.execute("BEGIN IMMEDIATE")
            else:
                self.conn.execute(f"SAVEPOINT sp_{depth}")
            self._tx_depth += 1
            try:
                yield self.conn
            except BaseException:
                self._tx_depth -= 1
                if depth == 0:
                    if self.conn.in_transaction:
                        self.conn.execute("ROLLBACK")
                else:
                    self.conn.execute(f"ROLLBACK TO SAVEPOINT sp_{depth}")
                    self.conn.execute(f"RELEASE SAVEPOINT sp_{depth}")
                raise
            else:
                self._tx_depth -= 1
                if depth == 0:
                    self.conn.execute("COMMIT")
                else:
                    self.conn.execute(f"RELEASE SAVEPOINT sp_{depth}")

    def close(self) -> None:
        """Close the underlying SQLite connection and release Windows WAL locks."""
        with self._lock:
            if not self._closed:
                self._closed = True
                self.conn.close()

    def __enter__(self) -> CoreDatabase:  # noqa: PYI034
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
