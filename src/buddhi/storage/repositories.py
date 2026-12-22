"""Typed Pydantic v2 repositories for Buddhi SQLite persistence."""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from pydantic import BaseModel, Field

from buddhi.storage.db import DatabaseManager, spill_large_output, utc_now_iso


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex
    return f"{prefix}_{uid}" if prefix else uid


class ProjectRecord(BaseModel):
    id: str
    root_path: str
    name: str
    settings: dict[str, Any] = Field(default_factory=dict)
    hook_trust_digests: dict[str, str] = Field(default_factory=dict)
    last_opened_at: str | None = None
    created_at: str
    updated_at: str


class ModelConfigRecord(BaseModel):
    id: str
    display_name: str
    hf_repo: str
    filename: str
    backend: str = "gpu"
    speculative_decoding: bool = False
    context_budget: int = 8000
    is_default: bool = False
    is_installed: bool = False
    local_path: str | None = None
    extra_args: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class ThreadRecord(BaseModel):
    id: str
    project_id: str | None = None
    title: str = ""
    status: str = "idle"
    model_id: str | None = None
    active_goal_id: str | None = None
    source: str = "cli"
    token_usage_total: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str
    archived_at: str | None = None


class TurnRecord(BaseModel):
    id: str
    thread_id: str
    turn_index: int
    goal_id: str | None = None
    status: str
    stop_reason: str | None = None
    model_id: str | None = None
    effort: str = "default"
    prompt_text: str
    final_text: str | None = None
    error_text: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    started_at: str
    completed_at: str | None = None


class TurnItemRecord(BaseModel):
    id: str
    turn_id: str
    thread_id: str
    seq_in_turn: int
    item_type: str
    tool_name: str | None = None
    call_id: str | None = None
    status: str = "completed"
    content_text: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    token_count: int = 0
    created_at: str


class EventRecord(BaseModel):
    seq: int
    event_id: str
    method: str
    thread_id: str | None = None
    turn_id: str | None = None
    project_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class GoalRecord(BaseModel):
    id: str
    thread_id: str
    objective: str
    objective_version: int = 1
    state: str = "pending"
    verify_cmds: list[str] = Field(default_factory=list)
    proposed_checks: list[dict[str, Any]] = Field(default_factory=list)
    progress_marker: str | None = None
    stall_count: int = 0
    rejection_count: int = 0
    held_claim_count: int = 0
    completed_turns: int = 0
    max_attempts: int | None = None
    escalation_reason: str | None = None
    created_at: str
    updated_at: str


class ApprovalRecord(BaseModel):
    id: str
    thread_id: str
    turn_id: str | None = None
    call_id: str | None = None
    tool_name: str
    risk_level: str
    args_summary: str
    args: dict[str, Any] = Field(default_factory=dict)
    status: str = "pending"
    decision_reason: str | None = None
    decided_by: str | None = None
    created_at: str
    decided_at: str | None = None


class WorkflowRunRecord(BaseModel):
    id: str
    project_id: str | None = None
    thread_id: str | None = None
    workflow_type: str
    title: str
    status: str = "pending"
    current_stage: str | None = None
    input_spec: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    error_text: str | None = None
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    updated_at: str


class AutomationRecord(BaseModel):
    id: str
    project_id: str
    name: str
    schedule_kind: str
    schedule_expr: str
    target_kind: str
    target_payload: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    next_run_at: str | None = None
    last_run_at: str | None = None
    last_status: str | None = None
    created_at: str
    updated_at: str


class Repositories:
    """Facade grouping typed SQLite repositories around DatabaseManager."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    # --- Projects & hook trust ---

    def upsert_project(self, root_path: str, name: str | None = None) -> ProjectRecord:
        now = utc_now_iso()
        resolved_name = (
            name or root_path.rstrip("/\\").split("/")[-1].split("\\")[-1] or "workspace"
        )
        with self.db.write_tx() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE root_path = ?", (root_path,)
            ).fetchone()
            if row is None:
                pid = new_id("proj")
                conn.execute(
                    "INSERT INTO projects "
                    "(id, root_path, name, last_opened_at, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (pid, root_path, resolved_name, now, now, now),
                )
                row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
            else:
                conn.execute(
                    "UPDATE projects SET last_opened_at = ?, updated_at = ? WHERE id = ?",
                    (now, now, row["id"]),
                )
                row = conn.execute("SELECT * FROM projects WHERE id = ?", (row["id"],)).fetchone()
        return _row_to_project(row)

    def get_hook_trust_digest(self, root_path: str) -> str | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT hook_trust_digests_json FROM projects WHERE root_path = ?", (root_path,)
            ).fetchone()
        if row is None:
            return None
        digests = json.loads(row["hook_trust_digests_json"])
        val = digests.get("bundle_sha256")
        return str(val) if val else None

    def set_hook_trust_digest(self, root_path: str, digest: str) -> None:
        project = self.upsert_project(root_path)
        digests = dict(project.hook_trust_digests)
        digests["bundle_sha256"] = digest
        digests["approved_at"] = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                "UPDATE projects SET hook_trust_digests_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(digests), utc_now_iso(), project.id),
            )

    # --- Threads, turns, turn items ---

    def create_thread(
        self,
        *,
        project_id: str | None = None,
        title: str = "",
        model_id: str | None = None,
        source: str = "cli",
        metadata: dict[str, Any] | None = None,
    ) -> ThreadRecord:
        now = utc_now_iso()
        tid = new_id("thr")
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO threads (
                    id, project_id, title, model_id, source,
                    metadata_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tid, project_id, title, model_id, source, json.dumps(metadata or {}), now, now),
            )
            row = conn.execute("SELECT * FROM threads WHERE id = ?", (tid,)).fetchone()
        return _row_to_thread(row)

    def get_thread(self, thread_id: str) -> ThreadRecord | None:
        with self.db.read_conn() as conn:
            row = conn.execute("SELECT * FROM threads WHERE id = ?", (thread_id,)).fetchone()
        return _row_to_thread(row) if row else None

    def list_threads(self, limit: int = 50, project_id: str | None = None) -> list[ThreadRecord]:
        with self.db.read_conn() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM threads WHERE project_id = ? AND archived_at IS NULL "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM threads WHERE archived_at IS NULL "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [_row_to_thread(r) for r in rows]

    def update_thread(
        self,
        thread_id: str,
        *,
        title: str | None = None,
        status: str | None = None,
        active_goal_id: str | None = None,
        clear_goal: bool = False,
        token_delta: int = 0,
    ) -> None:
        sets = ["updated_at = ?"]
        params: list[Any] = [utc_now_iso()]
        if title is not None:
            sets.append("title = ?")
            params.append(title)
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if clear_goal:
            sets.append("active_goal_id = NULL")
        elif active_goal_id is not None:
            sets.append("active_goal_id = ?")
            params.append(active_goal_id)
        if token_delta:
            sets.append("token_usage_total = token_usage_total + ?")
            params.append(token_delta)
        params.append(thread_id)
        with self.db.write_tx() as conn:
            conn.execute(f"UPDATE threads SET {', '.join(sets)} WHERE id = ?", params)

    def delete_thread(self, thread_id: str) -> bool:
        with self.db.write_tx() as conn:
            cur = conn.execute("DELETE FROM threads WHERE id = ?", (thread_id,))
        return cur.rowcount > 0

    def create_turn(
        self,
        thread_id: str,
        prompt_text: str,
        *,
        model_id: str | None = None,
        goal_id: str | None = None,
        status: str = "running",
    ) -> TurnRecord:
        now = utc_now_iso()
        turn_id = new_id("trn")
        with self.db.write_tx() as conn:
            idx_row = conn.execute(
                "SELECT COALESCE(MAX(turn_index), 0) + 1 FROM turns WHERE thread_id = ?",
                (thread_id,),
            ).fetchone()
            turn_index = int(idx_row[0])
            conn.execute(
                """
                INSERT INTO turns (
                    id, thread_id, turn_index, goal_id, status,
                    model_id, prompt_text, started_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (turn_id, thread_id, turn_index, goal_id, status, model_id, prompt_text, now),
            )
            conn.execute(
                "UPDATE threads SET status = ?, updated_at = ? WHERE id = ?",
                (status if status in {"running", "waiting_approval"} else "idle", now, thread_id),
            )
            row = conn.execute("SELECT * FROM turns WHERE id = ?", (turn_id,)).fetchone()
        return _row_to_turn(row)

    def complete_turn(
        self,
        turn_id: str,
        *,
        status: str,
        final_text: str | None = None,
        error_text: str | None = None,
        stop_reason: str | None = None,
        input_tokens: int = 0,
        output_tokens: int = 0,
    ) -> None:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                UPDATE turns
                SET status = ?, final_text = ?, error_text = ?, stop_reason = ?,
                    input_tokens = ?, output_tokens = ?, completed_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    final_text,
                    error_text,
                    stop_reason,
                    input_tokens,
                    output_tokens,
                    now,
                    turn_id,
                ),
            )
            row = conn.execute("SELECT thread_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
            if row:
                thread_status = (
                    "completed"
                    if status == "passed"
                    else ("error" if status in {"failed", "error"} else "idle")
                )
                conn.execute(
                    "UPDATE threads SET status = ?, "
                    "token_usage_total = token_usage_total + ?, updated_at = ? "
                    "WHERE id = ?",
                    (thread_status, input_tokens + output_tokens, now, row["thread_id"]),
                )

    def list_turns(self, thread_id: str, limit: int = 100) -> list[TurnRecord]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM turns WHERE thread_id = ? ORDER BY turn_index ASC LIMIT ?",
                (thread_id, limit),
            ).fetchall()
        return [_row_to_turn(r) for r in rows]

    def append_turn_item(
        self,
        turn_id: str,
        thread_id: str,
        item_type: str,
        content_text: str | None = None,
        *,
        tool_name: str | None = None,
        call_id: str | None = None,
        status: str = "completed",
        payload: dict[str, Any] | None = None,
        token_count: int = 0,
    ) -> TurnItemRecord:
        item_id = new_id("itm")
        now = utc_now_iso()
        final_payload = dict(payload or {})
        stored_text = content_text
        if content_text and item_type in {"terminal_output", "tool_result"}:
            stored_text, spill_file = spill_large_output(
                self.db.artifacts_dir, content_text, prefix=item_type
            )
            if spill_file:
                final_payload["artifact_file"] = spill_file
        with self.db.write_tx() as conn:
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(seq_in_turn), 0) + 1 FROM turn_items WHERE turn_id = ?",
                (turn_id,),
            ).fetchone()
            seq = int(seq_row[0])
            conn.execute(
                """
                INSERT INTO turn_items (
                    id, turn_id, thread_id, seq_in_turn, item_type, tool_name,
                    call_id, status, content_text, payload_json, token_count, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    turn_id,
                    thread_id,
                    seq,
                    item_type,
                    tool_name,
                    call_id,
                    status,
                    stored_text,
                    json.dumps(final_payload),
                    token_count,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM turn_items WHERE id = ?", (item_id,)).fetchone()
        return _row_to_turn_item(row)

    def list_turn_items(self, thread_id: str, limit: int = 500) -> list[TurnItemRecord]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM turn_items WHERE thread_id = ? "
                "ORDER BY created_at ASC, seq_in_turn ASC LIMIT ?",
                (thread_id, limit),
            ).fetchall()
        return [_row_to_turn_item(r) for r in rows]

    # --- Durable events (event/replay) ---

    def append_event(
        self,
        method: str,
        params: dict[str, Any],
        *,
        thread_id: str | None = None,
        turn_id: str | None = None,
        project_id: str | None = None,
    ) -> EventRecord:
        if method == "item.delta":
            raise ValueError("item.delta is live-only and MUST NOT be persisted")
        event_id = new_id("evt")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            cur = conn.execute(
                """
                INSERT INTO events (
                    event_id, method, thread_id, turn_id,
                    project_id, params_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, method, thread_id, turn_id, project_id, json.dumps(params), now),
            )
            seq = int(cur.lastrowid or 0)
        return EventRecord(
            seq=seq,
            event_id=event_id,
            method=method,
            thread_id=thread_id,
            turn_id=turn_id,
            project_id=project_id,
            params=params,
            created_at=now,
        )

    def replay_events(
        self,
        after_seq: int = 0,
        limit: int = 500,
        thread_id: str | None = None,
    ) -> dict[str, Any]:
        with self.db.read_conn() as conn:
            min_row = conn.execute(
                "SELECT MIN(seq) AS min_seq, MAX(seq) AS max_seq FROM events"
            ).fetchone()
            earliest_seq = int(min_row["min_seq"]) if min_row["min_seq"] is not None else 0
            latest_seq = int(min_row["max_seq"]) if min_row["max_seq"] is not None else 0
            gap_detected = bool(after_seq > 0 and earliest_seq > 0 and after_seq < earliest_seq - 1)
            if thread_id:
                rows = conn.execute(
                    "SELECT * FROM events WHERE seq > ? AND thread_id = ? ORDER BY seq ASC LIMIT ?",
                    (after_seq, thread_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM events WHERE seq > ? ORDER BY seq ASC LIMIT ?",
                    (after_seq, limit),
                ).fetchall()
        events = [_row_to_event(r).model_dump() for r in rows]
        return {
            "events": events,
            "earliest_seq": earliest_seq,
            "latest_seq": latest_seq,
            "gap_detected": gap_detected,
        }

    # --- Approvals ---

    def create_approval(
        self,
        *,
        thread_id: str,
        turn_id: str | None,
        call_id: str | None,
        tool_name: str,
        risk_level: str,
        args_summary: str,
        args: dict[str, Any],
    ) -> ApprovalRecord:
        aid = new_id("apr")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO approvals (
                    id, thread_id, turn_id, call_id, tool_name, risk_level,
                    args_summary, args_json, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    aid,
                    thread_id,
                    turn_id,
                    call_id,
                    tool_name,
                    risk_level,
                    args_summary,
                    json.dumps(args),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (aid,)).fetchone()
        return _row_to_approval(row)

    def resolve_approval(
        self,
        approval_id: str,
        *,
        status: str,
        decided_by: str,
        reason: str | None = None,
    ) -> ApprovalRecord | None:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                "UPDATE approvals SET status = ?, decided_by = ?, "
                "decision_reason = ?, decided_at = ? WHERE id = ?",
                (status, decided_by, reason, now, approval_id),
            )
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        return _row_to_approval(row) if row else None

    def list_approvals(self, pending_only: bool = False, limit: int = 100) -> list[ApprovalRecord]:
        with self.db.read_conn() as conn:
            if pending_only:
                rows = conn.execute(
                    "SELECT * FROM approvals WHERE status = 'pending' "
                    "ORDER BY created_at ASC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approvals ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [_row_to_approval(r) for r in rows]

    # --- Goals ---

    def create_goal(
        self,
        thread_id: str,
        objective: str,
        verify_cmds: list[str] | None = None,
        max_attempts: int | None = None,
    ) -> GoalRecord:
        gid = new_id("gol")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                "UPDATE goals SET state = 'cleared', updated_at = ? "
                "WHERE thread_id = ? AND state IN "
                "('pending', 'running', 'verify', 'retry', 'paused')",
                (now, thread_id),
            )
            conn.execute(
                """
                INSERT INTO goals (
                    id, thread_id, objective, verify_cmds_json,
                    max_attempts, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (gid, thread_id, objective, json.dumps(verify_cmds or []), max_attempts, now, now),
            )
            conn.execute(
                "UPDATE threads SET active_goal_id = ?, updated_at = ? WHERE id = ?",
                (gid, now, thread_id),
            )
            row = conn.execute("SELECT * FROM goals WHERE id = ?", (gid,)).fetchone()
        return _row_to_goal(row)

    def get_goal(self, goal_id: str) -> GoalRecord | None:
        with self.db.read_conn() as conn:
            row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        return _row_to_goal(row) if row else None

    def get_active_goal(self, thread_id: str) -> GoalRecord | None:
        with self.db.read_conn() as conn:
            row = conn.execute(
                "SELECT * FROM goals WHERE thread_id = ? AND state IN "
                "('pending', 'running', 'verify', 'retry', 'paused') "
                "ORDER BY created_at DESC LIMIT 1",
                (thread_id,),
            ).fetchone()
        return _row_to_goal(row) if row else None

    def update_goal(self, goal_id: str, **fields: Any) -> GoalRecord | None:
        allowed = {
            "objective",
            "objective_version",
            "state",
            "verify_cmds",
            "proposed_checks",
            "progress_marker",
            "stall_count",
            "rejection_count",
            "held_claim_count",
            "completed_turns",
            "escalation_reason",
        }
        sets = ["updated_at = ?"]
        params: list[Any] = [utc_now_iso()]
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "verify_cmds":
                sets.append("verify_cmds_json = ?")
                params.append(json.dumps(value))
            elif key == "proposed_checks":
                sets.append("proposed_checks_json = ?")
                params.append(json.dumps(value))
            else:
                sets.append(f"{key} = ?")
                params.append(value)
        params.append(goal_id)
        with self.db.write_tx() as conn:
            conn.execute(f"UPDATE goals SET {', '.join(sets)} WHERE id = ?", params)
            row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        return _row_to_goal(row) if row else None

    def record_goal_verdict(
        self,
        *,
        goal_id: str,
        turn_id: str | None,
        objective_version: int,
        stage: str,
        confirmed: bool,
        impossible: bool = False,
        stale: bool = False,
        conflict: bool = False,
        faithfulness: float | None = None,
        tokens: int = 0,
        progress_marker: str | None = None,
        justification: str,
        evidence: dict[str, Any] | None = None,
    ) -> str:
        vid = new_id("vrd")
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO goal_verdicts (
                    id, goal_id, turn_id, objective_version, stage, confirmed,
                    impossible, stale, conflict, faithfulness, tokens,
                    progress_marker, justification, evidence_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    vid,
                    goal_id,
                    turn_id,
                    objective_version,
                    stage,
                    int(confirmed),
                    int(impossible),
                    int(stale),
                    int(conflict),
                    faithfulness,
                    tokens,
                    progress_marker,
                    justification,
                    json.dumps(evidence or {}),
                    utc_now_iso(),
                ),
            )
        return vid

    # --- Workflows & Automations ---

    def create_workflow_run(
        self,
        *,
        workflow_type: str,
        title: str,
        input_spec: dict[str, Any],
        project_id: str | None = None,
        thread_id: str | None = None,
    ) -> WorkflowRunRecord:
        wid = new_id("wfr")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO workflow_runs (
                    id, project_id, thread_id, workflow_type, title,
                    input_spec_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wid,
                    project_id,
                    thread_id,
                    workflow_type,
                    title,
                    json.dumps(input_spec),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM workflow_runs WHERE id = ?", (wid,)).fetchone()
        return _row_to_workflow_run(row)

    def update_workflow_run(
        self,
        workflow_id: str,
        *,
        status: str | None = None,
        current_stage: str | None = None,
        output_summary: dict[str, Any] | None = None,
        error_text: str | None = None,
    ) -> WorkflowRunRecord | None:
        now = utc_now_iso()
        sets = ["updated_at = ?"]
        params: list[Any] = [now]
        if status is not None:
            sets.append("status = ?")
            params.append(status)
            if status == "running":
                sets.append("started_at = COALESCE(started_at, ?)")
                params.append(now)
            elif status in {"completed", "failed", "cancelled"}:
                sets.append("completed_at = ?")
                params.append(now)
        if current_stage is not None:
            sets.append("current_stage = ?")
            params.append(current_stage)
        if output_summary is not None:
            sets.append("output_summary_json = ?")
            params.append(json.dumps(output_summary))
        if error_text is not None:
            sets.append("error_text = ?")
            params.append(error_text)
        params.append(workflow_id)
        with self.db.write_tx() as conn:
            conn.execute(f"UPDATE workflow_runs SET {', '.join(sets)} WHERE id = ?", params)
            row = conn.execute(
                "SELECT * FROM workflow_runs WHERE id = ?", (workflow_id,)
            ).fetchone()
        return _row_to_workflow_run(row) if row else None

    def list_workflow_runs(self, limit: int = 50) -> list[WorkflowRunRecord]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM workflow_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row_to_workflow_run(r) for r in rows]

    def upsert_workflow_stage(
        self,
        workflow_run_id: str,
        stage_name: str,
        stage_index: int,
        *,
        status: str,
        output: dict[str, Any] | None = None,
        error_text: str | None = None,
    ) -> str:
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            existing = conn.execute(
                "SELECT id FROM workflow_stages WHERE workflow_run_id = ? AND stage_name = ?",
                (workflow_run_id, stage_name),
            ).fetchone()
            if existing is None:
                sid = new_id("wfs")
                conn.execute(
                    """
                    INSERT INTO workflow_stages (
                        id, workflow_run_id, stage_index, stage_name, status,
                        output_json, error_text, started_at, completed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sid,
                        workflow_run_id,
                        stage_index,
                        stage_name,
                        status,
                        json.dumps(output or {}),
                        error_text,
                        now if status == "running" else None,
                        now if status in {"completed", "failed", "skipped"} else None,
                    ),
                )
                return sid
            sid = str(existing["id"])
            conn.execute(
                """
                UPDATE workflow_stages
                SET status = ?,
                    output_json = COALESCE(?, output_json),
                    error_text = COALESCE(?, error_text),
                    started_at = CASE
                        WHEN ? = 'running' THEN COALESCE(started_at, ?)
                        ELSE started_at
                    END,
                    completed_at = CASE
                        WHEN ? IN ('completed', 'failed', 'skipped') THEN ?
                        ELSE completed_at
                    END
                WHERE id = ?
                """,
                (
                    status,
                    json.dumps(output) if output is not None else None,
                    error_text,
                    status,
                    now,
                    status,
                    now,
                    sid,
                ),
            )
            return sid

    def list_workflow_stages(self, workflow_run_id: str) -> list[dict[str, Any]]:
        with self.db.read_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM workflow_stages WHERE workflow_run_id = ? ORDER BY stage_index ASC",
                (workflow_run_id,),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "workflow_run_id": r["workflow_run_id"],
                "stage_name": r["stage_name"],
                "stage_index": int(r["stage_index"]),
                "status": r["status"],
                "output": json.loads(r["output_json"]),
                "error_text": r["error_text"],
                "started_at": r["started_at"],
                "completed_at": r["completed_at"],
            }
            for r in rows
        ]

    def create_automation(
        self,
        *,
        project_id: str,
        name: str,
        schedule_kind: str,
        schedule_expr: str,
        target_kind: str,
        target_payload: dict[str, Any],
        next_run_at: str | None = None,
    ) -> AutomationRecord:
        aid = new_id("aut")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO automations (
                    id, project_id, name, schedule_kind, schedule_expr, target_kind,
                    target_payload_json, next_run_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aid,
                    project_id,
                    name,
                    schedule_kind,
                    schedule_expr,
                    target_kind,
                    json.dumps(target_payload),
                    next_run_at,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM automations WHERE id = ?", (aid,)).fetchone()
        return _row_to_automation(row)

    def list_automations(self) -> list[AutomationRecord]:
        with self.db.read_conn() as conn:
            rows = conn.execute("SELECT * FROM automations ORDER BY created_at DESC").fetchall()
        return [_row_to_automation(r) for r in rows]

    def toggle_automation(self, automation_id: str, enabled: bool) -> AutomationRecord | None:
        with self.db.write_tx() as conn:
            conn.execute(
                "UPDATE automations SET enabled = ?, updated_at = ? WHERE id = ?",
                (int(enabled), utc_now_iso(), automation_id),
            )
            row = conn.execute(
                "SELECT * FROM automations WHERE id = ?", (automation_id,)
            ).fetchone()
        return _row_to_automation(row) if row else None

    def delete_automation(self, automation_id: str) -> bool:
        with self.db.write_tx() as conn:
            cur = conn.execute("DELETE FROM automations WHERE id = ?", (automation_id,))
        return cur.rowcount > 0

    def record_automation_run(
        self,
        automation_id: str,
        *,
        trigger_kind: str = "schedule",
        status: str = "running",
        thread_id: str | None = None,
        workflow_run_id: str | None = None,
        summary_text: str | None = None,
        error_text: str | None = None,
        next_run_at: str | None = None,
    ) -> str:
        rid = new_id("aru")
        now = utc_now_iso()
        with self.db.write_tx() as conn:
            conn.execute(
                """
                INSERT INTO automation_runs (
                    id, automation_id, thread_id, workflow_run_id, trigger_kind,
                    status, summary_text, error_text, started_at, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    automation_id,
                    thread_id,
                    workflow_run_id,
                    trigger_kind,
                    status,
                    summary_text,
                    error_text,
                    now,
                    now if status in {"passed", "failed", "cancelled", "skipped"} else None,
                ),
            )
            conn.execute(
                "UPDATE automations SET last_run_at = ?, last_status = ?, "
                "next_run_at = COALESCE(?, next_run_at), updated_at = ? WHERE id = ?",
                (
                    now,
                    status
                    if status in {"running", "passed", "failed", "skipped", "cancelled"}
                    else "running",
                    next_run_at,
                    now,
                    automation_id,
                ),
            )
        return rid

    def list_automation_runs(
        self, automation_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self.db.read_conn() as conn:
            if automation_id:
                rows = conn.execute(
                    "SELECT * FROM automation_runs WHERE automation_id = ? "
                    "ORDER BY started_at DESC LIMIT ?",
                    (automation_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM automation_runs ORDER BY started_at DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]


def _row_to_project(row: sqlite3.Row) -> ProjectRecord:
    return ProjectRecord(
        id=row["id"],
        root_path=row["root_path"],
        name=row["name"],
        settings=json.loads(row["settings_json"]),
        hook_trust_digests=json.loads(row["hook_trust_digests_json"]),
        last_opened_at=row["last_opened_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_thread(row: sqlite3.Row) -> ThreadRecord:
    return ThreadRecord(
        id=row["id"],
        project_id=row["project_id"],
        title=row["title"],
        status=row["status"],
        model_id=row["model_id"],
        active_goal_id=row["active_goal_id"],
        source=row["source"],
        token_usage_total=int(row["token_usage_total"]),
        metadata=json.loads(row["metadata_json"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        archived_at=row["archived_at"],
    )


def _row_to_turn(row: sqlite3.Row) -> TurnRecord:
    return TurnRecord(
        id=row["id"],
        thread_id=row["thread_id"],
        turn_index=int(row["turn_index"]),
        goal_id=row["goal_id"],
        status=row["status"],
        stop_reason=row["stop_reason"],
        model_id=row["model_id"],
        effort=row["effort"],
        prompt_text=row["prompt_text"],
        final_text=row["final_text"],
        error_text=row["error_text"],
        input_tokens=int(row["input_tokens"]),
        output_tokens=int(row["output_tokens"]),
        started_at=row["started_at"],
        completed_at=row["completed_at"],
    )


def _row_to_turn_item(row: sqlite3.Row) -> TurnItemRecord:
    return TurnItemRecord(
        id=row["id"],
        turn_id=row["turn_id"],
        thread_id=row["thread_id"],
        seq_in_turn=int(row["seq_in_turn"]),
        item_type=row["item_type"],
        tool_name=row["tool_name"],
        call_id=row["call_id"],
        status=row["status"],
        content_text=row["content_text"],
        payload=json.loads(row["payload_json"]),
        token_count=int(row["token_count"]),
        created_at=row["created_at"],
    )


def _row_to_event(row: sqlite3.Row) -> EventRecord:
    return EventRecord(
        seq=int(row["seq"]),
        event_id=row["event_id"],
        method=row["method"],
        thread_id=row["thread_id"],
        turn_id=row["turn_id"],
        project_id=row["project_id"],
        params=json.loads(row["params_json"]),
        created_at=row["created_at"],
    )


def _row_to_goal(row: sqlite3.Row) -> GoalRecord:
    return GoalRecord(
        id=row["id"],
        thread_id=row["thread_id"],
        objective=row["objective"],
        objective_version=int(row["objective_version"]),
        state=row["state"],
        verify_cmds=json.loads(row["verify_cmds_json"]),
        proposed_checks=json.loads(row["proposed_checks_json"]),
        progress_marker=row["progress_marker"],
        stall_count=int(row["stall_count"]),
        rejection_count=int(row["rejection_count"]),
        held_claim_count=int(row["held_claim_count"]),
        completed_turns=int(row["completed_turns"]),
        max_attempts=row["max_attempts"],
        escalation_reason=row["escalation_reason"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_approval(row: sqlite3.Row) -> ApprovalRecord:
    return ApprovalRecord(
        id=row["id"],
        thread_id=row["thread_id"],
        turn_id=row["turn_id"],
        call_id=row["call_id"],
        tool_name=row["tool_name"],
        risk_level=row["risk_level"],
        args_summary=row["args_summary"],
        args=json.loads(row["args_json"]),
        status=row["status"],
        decision_reason=row["decision_reason"],
        decided_by=row["decided_by"],
        created_at=row["created_at"],
        decided_at=row["decided_at"],
    )


def _row_to_workflow_run(row: sqlite3.Row) -> WorkflowRunRecord:
    return WorkflowRunRecord(
        id=row["id"],
        project_id=row["project_id"],
        thread_id=row["thread_id"],
        workflow_type=row["workflow_type"],
        title=row["title"],
        status=row["status"],
        current_stage=row["current_stage"],
        input_spec=json.loads(row["input_spec_json"]),
        output_summary=json.loads(row["output_summary_json"]),
        error_text=row["error_text"],
        created_at=row["created_at"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        updated_at=row["updated_at"],
    )


def _row_to_automation(row: sqlite3.Row) -> AutomationRecord:
    return AutomationRecord(
        id=row["id"],
        project_id=row["project_id"],
        name=row["name"],
        schedule_kind=row["schedule_kind"],
        schedule_expr=row["schedule_expr"],
        target_kind=row["target_kind"],
        target_payload=json.loads(row["target_payload_json"]),
        enabled=bool(row["enabled"]),
        next_run_at=row["next_run_at"],
        last_run_at=row["last_run_at"],
        last_status=row["last_status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
