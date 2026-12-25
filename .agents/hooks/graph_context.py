#!/usr/bin/env python3
"""Mechanical PreToolUse & SessionStart hook: graph_context.py

Provides fast (<50ms, stdlib only, fail-open) context injection:
- SessionStart: detects git staleness between tree-graph.db built_at_commit and HEAD.
- PreToolUse: injects file symbol summary, community label, and caller/callee counts.
- Metrics: appends fail-open JSONL events to `~/.buddhi/metrics-spool.jsonl` so DuckDB
  ingests hook code-graph reads on the next MetricsStore write (zero DuckDB lock contention).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_IGNORED_PREFIXES = (".git/", ".buddhi/", ".venv/", "node_modules/", "temp/")
_PATH_KEYS = ("file_path", "filepath", "AbsolutePath", "TargetFile", "path", "Path", "SearchPath")
_OUTER_KEYS = ("input", "tool_input", "parameters", "args")


def _compute_repo_id(repo_root: Path) -> str:
    """Match buddhi.core.paths.compute_repo_id without importing the package."""
    normalized = str(repo_root.resolve()).replace("\\", "/").casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def _resolve_metrics_spool() -> Path | None:
    """Return metrics-spool.jsonl path unless metrics are opted out via BUDDHI_METRICS."""
    raw_met = os.environ.get("BUDDHI_METRICS", "").strip().lower()
    if raw_met in {"0", "false", "no", "off"}:
        return None
    env_metrics_db = os.environ.get("BUDDHI_METRICS_DB", "").strip()
    if env_metrics_db:
        return Path(env_metrics_db).expanduser().resolve().parent / "metrics-spool.jsonl"
    env_home = os.environ.get("BUDDHI_HOME", "").strip()
    buddhi_home = Path(env_home).expanduser() if env_home else Path.home() / ".buddhi"
    return buddhi_home.resolve() / "metrics-spool.jsonl"


def _log_metric_event(
    *,
    action: str,
    repo_root: Path,
    session_id: str | None,
    query_text: str | None,
    result_count: int,
    est_tokens: int,
    duration_ms: float,
    status: str = "ok",
    tool_name: str | None = None,
) -> None:
    """Fail-open append of a MetricEvent-compatible line to metrics-spool.jsonl."""
    try:
        spool_path = _resolve_metrics_spool()
        if spool_path is None:
            return
        spool_path.parent.mkdir(parents=True, exist_ok=True)
        meta: dict[str, Any] = {}
        if tool_name:
            meta["tool_name"] = tool_name
        record: dict[str, Any] = {
            "event_id": uuid.uuid4().hex,
            "ts": datetime.now(timezone.utc).isoformat(),
            "session_id": session_id or uuid.uuid4().hex[:16],
            "repo_id": _compute_repo_id(repo_root),
            "source": "hook",
            "tool_or_cmd": "graph_context",
            "action": action,
            "phase": None,
            "query_text": query_text,
            "result_count": result_count,
            "gated_count": 0,
            "est_tokens": est_tokens,
            "duration_ms": round(duration_ms, 3),
            "status": status,
            "error_code": None,
            "metadata_json": json.dumps(meta, separators=(",", ":")) if meta else "{}",
            "invocations": [],
        }
        line = json.dumps(record, separators=(",", ":")) + "\n"
        with spool_path.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        return


def _resolve_repo_root(payload: dict[str, Any]) -> Path:
    """Locate the repo root from payload cwd, script location (<repo>/.agents/hooks), or cwd."""
    starts: list[Path] = []
    payload_cwd = payload.get("cwd")
    if isinstance(payload_cwd, str) and payload_cwd.strip():
        starts.append(Path(payload_cwd).expanduser())
    # Script resides at <repo>/.agents/hooks/graph_context.py
    script_parent = Path(__file__).resolve().parent
    if script_parent.name == "hooks" and script_parent.parent.name == ".agents":
        starts.append(script_parent.parent.parent)
    starts.append(Path.cwd())

    for start in starts:
        try:
            base = start.resolve()
        except OSError:
            continue
        if base.is_file():
            base = base.parent
        for candidate in (base, *base.parents):
            if (candidate / ".buddhi" / "graphs" / "tree-graph.db").is_file():
                return candidate
        for candidate in (base, *base.parents):
            if (candidate / ".git").exists() or (candidate / ".buddhi").exists():
                return candidate

    return Path.cwd().resolve()


def _resolve_db_path(root: Path) -> Path | None:
    candidate = root / ".buddhi" / "graphs" / "tree-graph.db"
    return candidate if candidate.is_file() else None


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def _handle_session_start(
    root: Path, db_path: Path | None, payload: dict[str, Any]
) -> dict[str, Any]:
    if not db_path:
        return {}

    t0 = time.perf_counter_ns()
    built_commit: str | None = None
    status = "ok"
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.03)
        try:
            cur = conn.cursor()
            cur.execute("SELECT value FROM meta WHERE key = 'built_at_commit'")
            row = cur.fetchone()
            if row and row[0]:
                built_commit = str(row[0])
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        status = "error"

    if not built_commit:
        _log_metric_event(
            action="session_start",
            repo_root=root,
            session_id=str(payload.get("session_id")) if payload.get("session_id") else None,
            query_text="built_at_commit",
            result_count=0,
            est_tokens=0,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            status=status,
        )
        return {}

    git_head: str | None = None
    git_head_file = root / ".git" / "HEAD"
    if git_head_file.is_file():
        try:
            head_content = git_head_file.read_text(encoding="utf-8").strip()
            if not head_content.startswith("ref:"):
                git_head = head_content
            else:
                ref_file = root / ".git" / head_content[4:].strip()
                if ref_file.is_file():
                    git_head = ref_file.read_text(encoding="utf-8").strip()
        except OSError:
            pass

    res: dict[str, Any] = {}
    hint = ""
    if git_head and built_commit != git_head:
        hint = (
            f"[Buddhi Graph] tree-graph.db was built at commit {built_commit[:8]} "
            f"(HEAD is {git_head[:8]}). Consider running `buddhi generate` to refresh."
        )
        res = {"additionalContext": hint}

    _log_metric_event(
        action="session_start",
        repo_root=root,
        session_id=str(payload.get("session_id")) if payload.get("session_id") else None,
        query_text="built_at_commit",
        result_count=1 if hint else 0,
        est_tokens=_estimate_tokens(hint),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        status=status,
    )
    return res


def _extract_target_file(payload: dict[str, Any], root: Path) -> str | None:
    candidates: list[str] = []
    for key in _PATH_KEYS:
        val = payload.get(key)
        if isinstance(val, str):
            candidates.append(val)

    for outer in _OUTER_KEYS:
        inner_obj = payload.get(outer)
        if isinstance(inner_obj, dict):
            for key in _PATH_KEYS:
                val = inner_obj.get(key)
                if isinstance(val, str):
                    candidates.append(val)

    for raw in candidates:
        norm = raw.replace("\\", "/").strip()
        if not norm:
            continue
        try:
            cand_p = (root / norm).resolve()
            if cand_p.is_relative_to(root):
                rel = cand_p.relative_to(root).as_posix()
                if rel and not any(rel.startswith(ex) for ex in _IGNORED_PREFIXES):
                    return rel
        except (ValueError, OSError):
            continue
    return None


def _handle_pre_tool_use(
    root: Path, db_path: Path | None, payload: dict[str, Any]
) -> dict[str, Any]:
    target_rel = _extract_target_file(payload, root)
    if not target_rel or not db_path:
        return {"decision": "allow"}

    t0 = time.perf_counter_ns()
    tool_name = str(payload["tool_name"]) if isinstance(payload.get("tool_name"), str) else None
    session_id = str(payload["session_id"]) if payload.get("session_id") else None

    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.03)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT
                    n.name, n.kind, n.community_id, c.label, c.cohesion,
                    (
                        SELECT COUNT(*) FROM edges e
                        WHERE e.target_id = n.id AND e.kind IN ('calls', 'inherits')
                    ) AS in_deg,
                    (
                        SELECT COUNT(*) FROM edges e
                        WHERE e.source_id = n.id AND e.kind IN ('calls', 'inherits')
                    ) AS out_deg
                FROM nodes n
                LEFT JOIN communities c ON c.id = n.community_id
                WHERE n.file_path = ? AND n.kind IN ('class', 'function', 'method')
                ORDER BY in_deg DESC, n.start_line ASC
                LIMIT 8
                """,
                (target_rel,),
            )
            rows = cur.fetchall()
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        _log_metric_event(
            action="pre_tool_use",
            repo_root=root,
            session_id=session_id,
            query_text=target_rel,
            result_count=0,
            est_tokens=0,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            status="error",
            tool_name=tool_name,
        )
        return {"decision": "allow"}

    if not rows:
        _log_metric_event(
            action="pre_tool_use",
            repo_root=root,
            session_id=session_id,
            query_text=target_rel,
            result_count=0,
            est_tokens=0,
            duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
            tool_name=tool_name,
        )
        return {"decision": "allow"}

    comm_label = (
        rows[0][3] or f"Community {rows[0][2]}" if rows[0][2] is not None else "unclustered"
    )
    cohesion = rows[0][4] if rows[0][4] is not None else 0.0
    top_symbols = [f"{r[0]} ({r[1]}, in:{r[5]}, out:{r[6]})" for r in rows[:4]]
    hint = (
        f"[Buddhi Graph] {target_rel}: {len(rows)} symbols | "
        f"Community: '{comm_label}' (cohesion {cohesion}) | Symbols: {', '.join(top_symbols)}"
    )
    _log_metric_event(
        action="pre_tool_use",
        repo_root=root,
        session_id=session_id,
        query_text=target_rel,
        result_count=len(rows),
        est_tokens=_estimate_tokens(hint),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        tool_name=tool_name,
    )
    return {"decision": "allow", "additionalContext": hint}


def main() -> None:
    try:
        raw = sys.stdin.read(262144)
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
    except (json.JSONDecodeError, OSError, ValueError):
        payload = {}

    root = _resolve_repo_root(payload)
    db_path = _resolve_db_path(root)

    event_name = str(payload.get("hook_event_name", "")).strip()
    if event_name == "SessionStart" or (
        "session_id" in payload and "tool_name" not in payload
    ):
        res = _handle_session_start(root, db_path, payload)
    else:
        res = _handle_pre_tool_use(root, db_path, payload)

    print(json.dumps(res))


if __name__ == "__main__":
    main()
