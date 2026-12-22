"""Multi-client session registry, bounded WebSocket broadcaster, and Phase 3 RPC handlers."""

from __future__ import annotations

import asyncio
import datetime
import json
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from buddhi import __version__
from buddhi.core.context_manager import DEFAULT_MAX_TOKEN_BUDGET, ContextManager
from buddhi.core.db import CoreDatabase
from buddhi.core.embeddings import create_embedding_provider
from buddhi.core.errors import CoreError
from buddhi.core.memory_engine import MemoryEngine
from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore
from buddhi.daemon.goal_loop import GoalResult, GoalRunner
from buddhi.daemon.litert_adapter import LiteRTLMAdapter, ModelAdapter
from buddhi.daemon.protocol import (
    DAEMON_RPC_METHODS,
    DRAIN_ALLOWED_METHODS,
    ERR_INTERNAL,
    ERR_INVALID_PARAMS,
    ERR_METHOD_NOT_FOUND,
    ERR_SERVICE_DRAINING,
    MAX_OUTBOX_BYTES,
    MAX_OUTBOX_FRAMES,
    MAX_WS_CLIENTS,
    NORMAL_CONCURRENCY_CAP,
    SLOW_CONCURRENCY_CAP,
    WS_CLOSE_GOING_AWAY,
    WS_CLOSE_TRY_AGAIN_LATER,
    JsonRpcNotification,
    JsonRpcRequest,
    JsonRpcResponse,
    error_response,
    ok_response,
)
from buddhi.memory.security import redact_secrets

EVENT_REPLAY_BUFFER_SIZE = 512


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


@dataclass
class ClientConnection:
    """Bounded per-client WebSocket outbox preventing silent message drops."""

    client_id: str
    max_frames: int = MAX_OUTBOX_FRAMES
    max_bytes: int = MAX_OUTBOX_BYTES
    queue: asyncio.Queue[str] = field(init=False)
    pong_event: asyncio.Event = field(init=False)
    last_activity: float = field(default_factory=time.monotonic)
    queued_bytes: int = 0
    closed: bool = False
    overflowed: bool = False
    close_code: int = WS_CLOSE_GOING_AWAY

    def __post_init__(self) -> None:
        self.queue = asyncio.Queue(maxsize=self.max_frames)
        self.pong_event = asyncio.Event()

    def mark_activity(self) -> None:
        self.last_activity = time.monotonic()
        self.pong_event.set()

    def enqueue(self, payload: str) -> bool:
        """Enqueue UTF-8 JSON text; return ``False`` (and mark overflow) when full."""
        if self.closed:
            return False
        size = len(payload.encode("utf-8"))
        if self.queue.full() or (self.queued_bytes + size > self.max_bytes):
            self.overflowed = True
            self.close_code = WS_CLOSE_TRY_AGAIN_LATER
            self.closed = True
            return False
        self.queue.put_nowait(payload)
        self.queued_bytes += size
        return True

    def mark_sent(self, payload: str) -> None:
        self.queued_bytes = max(0, self.queued_bytes - len(payload.encode("utf-8")))


class SessionManager:
    """Owns daemon SQLite substrate, concurrency caps, WS clients, and 9 RPC handlers."""

    def __init__(
        self,
        workspace: Path,
        *,
        db: CoreDatabase | None = None,
        adapter: ModelAdapter | None = None,
        instance_id: str | None = None,
        max_clients: int = MAX_WS_CLIENTS,
        max_outbox_frames: int = MAX_OUTBOX_FRAMES,
        max_outbox_bytes: int = MAX_OUTBOX_BYTES,
        verify_timeout: float = 120.0,
    ) -> None:
        self.workspace = workspace.resolve()
        self.instance_id = instance_id or uuid.uuid4().hex
        self._owns_db = db is None
        self.db = (
            db if db is not None else CoreDatabase(self.workspace, embedding_dim=768)
        )
        self.provider = create_embedding_provider(dimension=768)
        self.vector_store = ToolVectorStore(self.db, self.provider)
        self.schema_loader = LazySchemaLoader(self.db)
        self.memory_engine = MemoryEngine(self.db, self.provider)
        self.adapter: ModelAdapter = (
            adapter if adapter is not None else LiteRTLMAdapter()
        )
        self.verify_timeout = verify_timeout

        self.max_clients = max_clients
        self.max_outbox_frames = max_outbox_frames
        self.max_outbox_bytes = max_outbox_bytes

        self.draining = False
        self.shutdown_requested = asyncio.Event()
        self._clients: dict[str, ClientConnection] = {}
        self._active_tasks: set[asyncio.Task[Any]] = set()
        self._normal_sem = asyncio.Semaphore(NORMAL_CONCURRENCY_CAP)
        self._slow_sem = asyncio.Semaphore(SLOW_CONCURRENCY_CAP)

        # Bounded in-memory event ring buffer for ``event/replay``.
        self._event_seq = 0
        self._event_buffer: deque[dict[str, Any]] = deque(
            maxlen=EVENT_REPLAY_BUFFER_SIZE
        )
        # Active /goal lifecycle state (pause/resume/reopen/clear/checks).
        self._goal_resume_event = asyncio.Event()
        self._goal_resume_event.set()
        self._goal_cancel_event = asyncio.Event()
        self._active_goal_id: str | None = None
        self._confirmed_checks: list[str] = []
        self._proposed_checks: list[str] = []

    @property
    def client_count(self) -> int:
        return len(self._clients)

    @property
    def active_task_count(self) -> int:
        return len(self._active_tasks)

    def register_client(self) -> ClientConnection | None:
        """Register a WS client unless the concurrent-client cap is reached."""
        if len(self._clients) >= self.max_clients:
            return None
        conn = ClientConnection(
            client_id=uuid.uuid4().hex[:12],
            max_frames=self.max_outbox_frames,
            max_bytes=self.max_outbox_bytes,
        )
        self._clients[conn.client_id] = conn
        return conn

    def unregister_client(self, client_id: str) -> None:
        conn = self._clients.pop(client_id, None)
        if conn is not None:
            conn.closed = True

    def broadcast_raw(self, envelope: dict[str, Any]) -> None:
        """Stamp monotonic ``seq``, buffer for replay, and fan out to WS clients."""
        self._event_seq += 1
        stamped = dict(envelope)
        params = stamped.get("params")
        if isinstance(params, dict):
            safe_params = dict(params)
            for key in ("log_line", "message"):
                if isinstance(safe_params.get(key), str):
                    safe_params[key] = redact_secrets(safe_params[key])
            safe_params["seq"] = self._event_seq
            stamped["params"] = safe_params
        stamped["seq"] = self._event_seq
        self._event_buffer.append(stamped)

        payload = json.dumps(stamped, ensure_ascii=False)
        for conn in list(self._clients.values()):
            conn.enqueue(payload)

    def replay_events(self, *, since_seq: int = 0, limit: int = 200) -> dict[str, Any]:
        """Return buffered notifications with ``seq > since_seq``."""
        bounded = max(1, min(EVENT_REPLAY_BUFFER_SIZE, limit))
        matched = [ev for ev in self._event_buffer if int(ev.get("seq", 0)) > since_seq]
        oldest_seq = (
            int(self._event_buffer[0].get("seq", 0)) if self._event_buffer else 0
        )
        truncated = bool(since_seq > 0 and oldest_seq > since_seq + 1)
        return {
            "events": matched[:bounded],
            "latest_seq": self._event_seq,
            "truncated": truncated,
        }

    def _goal_status_sync(self) -> dict[str, Any]:
        active: dict[str, Any] | None = None
        if self._active_goal_id is not None:
            active = self._get_task_sync(self._active_goal_id)
        if active is None:
            rows = self._list_tasks_sync(None, 1)
            active = rows[0] if rows else None
        return {
            "active_goal": active,
            "paused": not self._goal_resume_event.is_set(),
            "checks": list(self._confirmed_checks),
            "proposed_checks": list(self._proposed_checks),
        }

    def _set_task_status_sync(self, task_id: str, status: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE task_runs SET status = ? WHERE id = ?",
                (status, task_id),
            )
        return self._get_task_sync(task_id)

    def broadcast_notification(self, method: str, params: dict[str, Any]) -> None:
        self.broadcast_raw(JsonRpcNotification(method=method, params=params).to_dict())

    def enter_drain(self) -> None:
        self.draining = True
        self.shutdown_requested.set()
        for conn in list(self._clients.values()):
            conn.close_code = WS_CLOSE_GOING_AWAY
            conn.closed = True

    async def close(self) -> None:
        """Cancel background tasks and close ``CoreDatabase`` if owned."""
        self.enter_drain()
        for task in list(self._active_tasks):
            task.cancel()
        if self._active_tasks:
            await asyncio.gather(*list(self._active_tasks), return_exceptions=True)
        self._active_tasks.clear()
        if self._owns_db:
            await asyncio.to_thread(self.db.close)

    def _health_sync(self) -> dict[str, Any]:
        ok, detail = self.adapter.is_available()
        active_tokens = 0
        active_session_id: str | None = None
        with self.db.lock:
            row = self.db.conn.execute(
                """
                SELECT session_id, active_token_count
                FROM session_state
                ORDER BY updated_at DESC
                LIMIT 1
                """
            ).fetchone()
            if row is not None:
                active_session_id = str(row["session_id"])
                active_tokens = int(row["active_token_count"])
        return {
            "status": "draining" if self.draining else "ok",
            "draining": self.draining,
            "pid": __import__("os").getpid(),
            "workspace": str(self.workspace),
            "instance_id": self.instance_id,
            "litert_available": ok,
            "litert_detail": detail,
            "model": self.adapter.model_name,
            "active_tasks": self.active_task_count,
            "ws_clients": self.client_count,
            "db_path": str(self.db.db_path),
            "max_token_budget": DEFAULT_MAX_TOKEN_BUDGET,
            "active_tokens": active_tokens,
            "active_session_id": active_session_id,
        }

    def _create_session_sync(self, max_token_budget: int) -> dict[str, Any]:
        session_id = f"sess:{uuid.uuid4().hex[:12]}"
        ContextManager(self.db, session_id, max_token_budget=max_token_budget)
        return {"session_id": session_id, "max_token_budget": max_token_budget}

    def _list_tasks_sync(self, status: str | None, limit: int) -> list[dict[str, Any]]:
        with self.db.lock:
            if status:
                rows = self.db.conn.execute(
                    "SELECT * FROM task_runs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = self.db.conn.execute(
                    "SELECT * FROM task_runs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def _get_task_sync(self, task_id: str) -> dict[str, Any] | None:
        with self.db.lock:
            row = self.db.conn.execute(
                "SELECT * FROM task_runs WHERE id = ?",
                (task_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def _query_graph_sync(
        self, query: str, kind: str | None, top_k: int
    ) -> dict[str, Any]:
        with self.db.lock:
            hits = self.vector_store.search(query, kind=kind, top_k=top_k)
            nodes = [h.to_dict() for h in hits]
            node_ids = [n["id"] for n in nodes]
            edges: list[dict[str, Any]] = []
            if node_ids:
                placeholders = ",".join("?" * len(node_ids))
                rows = self.db.conn.execute(
                    f"""
                    SELECT source_id, target_id, relation, weight, is_valid
                    FROM graph_edges
                    WHERE is_valid = 1 AND (source_id IN ({placeholders}) OR target_id IN ({placeholders}))
                    """,
                    node_ids + node_ids,
                ).fetchall()
                edges = [dict(r) for r in rows]
        return {"nodes": nodes, "edges": edges}

    def _search_memory_sync(
        self,
        query: str,
        top_k: int,
        include_archival: bool,
        include_superseded: bool = False,
    ) -> dict[str, Any]:
        with self.db.lock:
            hits = self.memory_engine.recall(
                query,
                top_k=top_k,
                include_archival=include_archival,
                include_superseded=include_superseded,
            )
        return {"notes": [h.to_dict() for h in hits]}

    async def _run_goal(
        self,
        *,
        goal: str,
        verify_cmd: str,
        target_files: list[str],
        max_attempts: int,
        parent_source: str,
        session_id: str | None,
        task_id: str,
    ) -> GoalResult:
        runner = GoalRunner(
            db=self.db,
            workspace=self.workspace,
            adapter=self.adapter,
            memory_engine=self.memory_engine,
            vector_store=self.vector_store,
            schema_loader=self.schema_loader,
            verify_timeout=self.verify_timeout,
        )

        async def _on_event(envelope: dict[str, Any]) -> None:
            self.broadcast_raw(envelope)

        self._active_goal_id = task_id
        self._goal_cancel_event.clear()
        self._goal_resume_event.set()
        return await runner.run(
            goal=goal,
            verify_cmd=verify_cmd,
            target_files=target_files,
            parent_source=parent_source,
            max_attempts=max_attempts,
            session_id=session_id,
            task_id=task_id,
            on_event=_on_event,
            resume_event=self._goal_resume_event,
            cancel_event=self._goal_cancel_event,
        )

    async def handle_request(self, req: JsonRpcRequest) -> JsonRpcResponse:
        """Dispatch a validated JSON-RPC 2.0 request to its Phase 3 handler."""
        if self.draining and req.method not in DRAIN_ALLOWED_METHODS:
            return error_response(
                req.id,
                ERR_SERVICE_DRAINING,
                "Daemon is draining and not accepting new requests.",
                data={"reason": "SERVICE_DRAINING", "retryable": True},
            )

        sem = self._slow_sem if req.method == "task.submit" else self._normal_sem
        async with sem:
            try:
                return await self._dispatch(req)
            except (ValueError, TypeError) as exc:
                return error_response(req.id, ERR_INVALID_PARAMS, str(exc))
            except CoreError as exc:
                return error_response(req.id, ERR_INTERNAL, redact_secrets(str(exc)))
            except Exception as exc:  # noqa: BLE001
                return error_response(
                    req.id,
                    ERR_INTERNAL,
                    redact_secrets(f"Internal daemon error: {exc}"),
                )

    async def _dispatch(self, req: JsonRpcRequest) -> JsonRpcResponse:
        method = req.method
        params = req.params

        if method == "initialize":
            return ok_response(
                req.id,
                {
                    "protocolVersion": "2.0",
                    "serverInfo": {
                        "name": "buddhi-daemon",
                        "version": __version__,
                        "instance_id": self.instance_id,
                    },
                    "capabilities": {"streaming": True, "localOnly": True},
                },
            )

        if method == "shutdown":
            self.enter_drain()
            return ok_response(req.id, {"status": "draining"})

        if method == "daemon.health":
            return ok_response(req.id, await asyncio.to_thread(self._health_sync))

        if method == "session.create":
            budget = int(params.get("max_token_budget", DEFAULT_MAX_TOKEN_BUDGET))
            return ok_response(
                req.id, await asyncio.to_thread(self._create_session_sync, budget)
            )

        if method == "task.list":
            status = params.get("status")
            if status is not None and not isinstance(status, str):
                raise ValueError("status must be a string")
            limit = int(params.get("limit", 50))
            return ok_response(
                req.id,
                {
                    "tasks": await asyncio.to_thread(
                        self._list_tasks_sync, status, limit
                    )
                },
            )

        if method == "task.get":
            task_id = params.get("task_id")
            if not isinstance(task_id, str) or not task_id:
                raise ValueError("task_id is required")
            row = await asyncio.to_thread(self._get_task_sync, task_id)
            return ok_response(req.id, {"task": row})

        if method == "graph.query":
            query = params.get("query", "")
            if not isinstance(query, str):
                raise ValueError("query must be a string")
            kind = params.get("kind")
            if kind is not None and not isinstance(kind, str):
                raise ValueError("kind must be a string")
            top_k = int(params.get("top_k", 5))
            return ok_response(
                req.id,
                await asyncio.to_thread(self._query_graph_sync, query, kind, top_k),
            )

        if method == "memory.search":
            query = params.get("query", "")
            if not isinstance(query, str):
                raise ValueError("query must be a string")
            top_k = int(params.get("top_k", 5))
            include_archival = bool(params.get("include_archival", False))
            include_superseded = bool(params.get("include_superseded", False))
            return ok_response(
                req.id,
                await asyncio.to_thread(
                    self._search_memory_sync,
                    query,
                    top_k,
                    include_archival,
                    include_superseded,
                ),
            )

        if method == "task.submit":
            goal = params.get("goal")
            verify_cmd = params.get("verify_cmd")
            target_files = params.get("target_files")
            if not isinstance(goal, str) or not goal.strip():
                raise ValueError("goal must be a non-empty string")
            if not isinstance(verify_cmd, str) or not verify_cmd.strip():
                raise ValueError("verify_cmd must be a non-empty string")
            if not isinstance(target_files, list) or not all(
                isinstance(f, str) for f in target_files
            ):
                raise ValueError("target_files must be a list of strings")

            max_attempts = int(params.get("max_attempts", 3))
            parent_source = str(params.get("parent_source", "daemon_rpc"))
            session_id = params.get("session_id")
            if session_id is not None and not isinstance(session_id, str):
                raise ValueError("session_id must be a string")
            wait = bool(params.get("wait", False))
            task_id = f"task:{uuid.uuid4().hex[:12]}"

            if wait:
                result = await self._run_goal(
                    goal=goal,
                    verify_cmd=verify_cmd,
                    target_files=target_files,
                    max_attempts=max_attempts,
                    parent_source=parent_source,
                    session_id=session_id,
                    task_id=task_id,
                )
                return ok_response(req.id, result.to_dict())

            async def _bg() -> None:
                await self._run_goal(
                    goal=goal,
                    verify_cmd=verify_cmd,
                    target_files=target_files,
                    max_attempts=max_attempts,
                    parent_source=parent_source,
                    session_id=session_id,
                    task_id=task_id,
                )

            bg_task = asyncio.create_task(_bg())
            self._active_tasks.add(bg_task)
            bg_task.add_done_callback(self._active_tasks.discard)
            return ok_response(
                req.id,
                {
                    "task_id": task_id,
                    "status": "running",
                    "created_at": _utc_now_iso(),
                },
            )

        if method not in DAEMON_RPC_METHODS:
            return error_response(
                req.id, ERR_METHOD_NOT_FOUND, f"Method not found: {method}"
            )

        if method == "event/replay":
            since_seq = int(params.get("since_seq", 0))
            limit = int(params.get("limit", 200))
            return ok_response(
                req.id, self.replay_events(since_seq=since_seq, limit=limit)
            )

        if method == "goal.status":
            return ok_response(req.id, await asyncio.to_thread(self._goal_status_sync))

        if method == "goal.pause":
            self._goal_resume_event.clear()
            target_id = params.get("task_id") or self._active_goal_id
            updated = (
                await asyncio.to_thread(
                    self._set_task_status_sync, str(target_id), "paused"
                )
                if target_id
                else None
            )
            return ok_response(req.id, {"status": "paused", "task": updated})

        if method == "goal.resume":
            self._goal_resume_event.set()
            target_id = params.get("task_id") or self._active_goal_id
            updated = (
                await asyncio.to_thread(
                    self._set_task_status_sync, str(target_id), "running"
                )
                if target_id
                else None
            )
            return ok_response(req.id, {"status": "running", "task": updated})

        if method == "goal.reopen":
            target_id = params.get("task_id") or self._active_goal_id
            if not target_id:
                raise ValueError("task_id is required when no active goal exists")
            self._goal_cancel_event.clear()
            self._goal_resume_event.set()
            self._active_goal_id = str(target_id)
            updated = await asyncio.to_thread(
                self._set_task_status_sync, str(target_id), "running"
            )
            return ok_response(req.id, {"status": "running", "task": updated})

        if method == "goal.clear":
            self._goal_cancel_event.set()
            self._goal_resume_event.set()
            target_id = params.get("task_id") or self._active_goal_id
            updated = (
                await asyncio.to_thread(
                    self._set_task_status_sync, str(target_id), "cleared"
                )
                if target_id
                else None
            )
            self._active_goal_id = None
            return ok_response(req.id, {"status": "cleared", "task": updated})

        if method == "goal.checks":
            sub_action = str(params.get("action", "show")).strip().lower()
            cmd = params.get("cmd")
            if sub_action == "add":
                if not isinstance(cmd, str) or not cmd.strip():
                    raise ValueError("cmd is required for goal.checks action='add'")
                self._proposed_checks.append(cmd.strip())
            elif sub_action == "confirm":
                self._confirmed_checks.extend(self._proposed_checks)
                self._proposed_checks.clear()
            elif sub_action == "dismiss":
                self._proposed_checks.clear()
            elif sub_action == "clear":
                self._confirmed_checks.clear()
                self._proposed_checks.clear()
            elif sub_action != "show":
                raise ValueError(
                    f"Invalid goal.checks action {sub_action!r}; expected show|add|confirm|dismiss|clear"
                )
            return ok_response(
                req.id,
                {
                    "checks": list(self._confirmed_checks),
                    "proposed_checks": list(self._proposed_checks),
                },
            )

        return error_response(
            req.id, ERR_METHOD_NOT_FOUND, f"Method not found: {method}"
        )
