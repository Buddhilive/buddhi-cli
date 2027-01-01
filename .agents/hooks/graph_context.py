#!/usr/bin/env python3
"""Antigravity 3-layer graph steering hook: graph_context.py (v3.0).

Stdlib-only, fast (<50ms), fail-open:
- PostToolUse on grep/find: appends compact `[Buddhi Graph Context]` (<250 tok) with
  1-hop callers/callees and Leiden cluster.
- PreToolUse on read_file: if target file has >300 lines and no narrow line range,
  returns the symbol skeleton and a soft-redirect advising `buddhi_get_context`.
- Session counter: after 2 consecutive raw grep/read_file calls, injects a 1-line
  steering reminder.
- Metrics: appends fail-open JSONL events to `~/.buddhi/metrics-spool.jsonl`.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_IGNORED_PREFIXES = (".git/", ".buddhi/", ".venv/", "node_modules/", "temp/")
_PATH_KEYS = ("file_path", "filepath", "AbsolutePath", "TargetFile", "path", "Path", "SearchPath")
_OUTER_KEYS = ("input", "tool_input", "parameters", "args")
_GREP_TOOLS = frozenset({"grep", "find", "grep_search", "find_by_name"})
_MAX_CONTEXT_CHARS = 1000  # ~250 tokens ceiling


def _compute_repo_id(repo_root: Path) -> str:
    normalized = str(repo_root.resolve()).replace("\\", "/").casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def _resolve_metrics_spool() -> Path | None:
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
    hook_type: str = "",
    status: str = "ok",
    tool_name: str | None = None,
) -> None:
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
            "query_text": query_text,
            "result_count": result_count,
            "est_tokens": est_tokens,
            "tokens_returned": est_tokens,
            "baseline_raw_tokens": 0,
            "tokens_saved": 0,
            "hook_type": hook_type or action,
            "duration_ms": round(duration_ms, 3),
            "status": status,
            "error_code": None,
            "metadata_json": json.dumps(meta, separators=(",", ":")) if meta else "{}",
        }
        with spool_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, separators=(",", ":")) + "\n")
    except OSError:
        return


def _bump_session_counter(session_id: str) -> int:
    """Increment consecutive raw grep/read_file counter in temp storage."""
    safe_sid = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)[:40] or "default"
    counter_path = Path(tempfile.gettempdir()) / f"buddhi_hook_streak_{safe_sid}.txt"
    count = 0
    try:
        if counter_path.is_file():
            count = int(counter_path.read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        count = 0
    count += 1
    try:
        counter_path.write_text(str(count), encoding="utf-8")
    except OSError:
        pass
    return count


def _resolve_repo_root(payload: dict[str, Any]) -> Path:
    starts: list[Path] = []
    payload_cwd = payload.get("cwd")
    if isinstance(payload_cwd, str) and payload_cwd.strip():
        starts.append(Path(payload_cwd).expanduser())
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
    return 0 if not text else max(1, (len(text) + 3) // 4)


def _extract_input_dict(payload: dict[str, Any]) -> dict[str, Any]:
    for outer in _OUTER_KEYS:
        obj = payload.get(outer)
        if isinstance(obj, dict):
            return obj
    return payload


def _extract_target_file(payload: dict[str, Any], root: Path) -> str | None:
    candidates: list[str] = []
    for key in _PATH_KEYS:
        val = payload.get(key)
        if isinstance(val, str):
            candidates.append(val)
    inner = _extract_input_dict(payload)
    for key in _PATH_KEYS:
        val = inner.get(key)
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


def _has_narrow_line_range(payload: dict[str, Any]) -> bool:
    inner = _extract_input_dict(payload)
    start = inner.get("StartLine") or inner.get("start_line")
    end = inner.get("EndLine") or inner.get("end_line")
    if isinstance(start, int) and isinstance(end, int) and end >= start:
        return (end - start) <= 250
    return False


def _query_file_skeleton(
    db_path: Path, target_rel: str
) -> tuple[list[tuple[Any, ...]], int]:
    """Return (symbol rows, file line_count) from SQLite."""
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.03)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT end_line FROM nodes WHERE file_path = ? AND kind = 'file' LIMIT 1",
            (target_rel,),
        )
        frow = cur.fetchone()
        line_count = int(frow[0]) if frow and frow[0] else 0
        cur.execute(
            """
            SELECT
                n.name, n.kind, n.start_line, n.end_line, n.community_id, c.label,
                (SELECT COUNT(*) FROM edges e WHERE e.target_id = n.id AND e.kind IN ('calls','inherits')) AS in_deg,
                (SELECT COUNT(*) FROM edges e WHERE e.source_id = n.id AND e.kind IN ('calls','inherits')) AS out_deg
            FROM nodes n
            LEFT JOIN communities c ON c.id = n.community_id
            WHERE n.file_path = ? AND n.kind IN ('class','function','method','route')
            ORDER BY in_deg DESC, n.start_line ASC
            LIMIT 12
            """,
            (target_rel,),
        )
        return cur.fetchall(), line_count
    finally:
        conn.close()


def _handle_pre_tool_use(
    root: Path, db_path: Path | None, payload: dict[str, Any]
) -> dict[str, Any]:
    target_rel = _extract_target_file(payload, root)
    session_id = str(payload.get("session_id") or "default")
    tool_name = str(payload.get("tool_name") or "")
    if not target_rel or not db_path:
        return {"decision": "allow"}

    t0 = time.perf_counter_ns()
    streak = _bump_session_counter(session_id)
    narrow = _has_narrow_line_range(payload)

    try:
        rows, line_count = _query_file_skeleton(db_path, target_rel)
    except (sqlite3.Error, OSError):
        _log_metric_event(
            action="pre_tool_use",
            hook_type="pre_read_file",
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
        return {"decision": "allow"}

    # Fallback line count check on disk for >300 line detection
    if line_count == 0:
        abs_f = root / target_rel
        if abs_f.is_file():
            try:
                line_count = len(abs_f.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                pass

    comm_label = rows[0][5] or (f"c{rows[0][4]}" if rows[0][4] is not None else "unclustered")
    if line_count > 300 and not narrow:
        skel = [f"{r[0]} ({r[1]} L{r[2]}-{r[3]}, in:{r[6]}, out:{r[7]})" for r in rows[:10]]
        hint = (
            f"[Buddhi Graph] {target_rel} has {line_count} lines (community: {comm_label}). "
            f"Use `buddhi_get_context` or read a specific line range.\n"
            f"Skeleton: " + ", ".join(skel)
        )
    else:
        top_symbols = [f"{r[0]} ({r[1]}, in:{r[6]}, out:{r[7]})" for r in rows[:4]]
        hint = (
            f"[Buddhi Graph] {target_rel}: {len(rows)} symbols | "
            f"Community: '{comm_label}' | Symbols: {', '.join(top_symbols)}"
        )

    if streak >= 2:
        hint += "\nTip: Call `buddhi_get_context(query)` instead of consecutive raw reads/greps."

    hint = hint[:_MAX_CONTEXT_CHARS]
    _log_metric_event(
        action="pre_tool_use",
        hook_type="pre_read_file",
        repo_root=root,
        session_id=session_id,
        query_text=target_rel,
        result_count=len(rows),
        est_tokens=_estimate_tokens(hint),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        tool_name=tool_name,
    )
    return {"decision": "allow", "additionalContext": hint}


def _handle_post_tool_use(
    root: Path, db_path: Path | None, payload: dict[str, Any]
) -> dict[str, Any]:
    if not db_path:
        return {}
    t0 = time.perf_counter_ns()
    session_id = str(payload.get("session_id") or "default")
    tool_name = str(payload.get("tool_name") or "")
    streak = _bump_session_counter(session_id)

    raw_out = str(payload.get("tool_output") or payload.get("output") or "")
    # Extract up to 3 file paths referenced in grep/find output
    matched_files: list[str] = []
    for m in re.finditer(
        r"([A-Za-z0-9_./-]+\.(?:py|ts|tsx|js|jsx|go|rs|java|sql|yaml|yml|md))", raw_out
    ):
        cand = m.group(1).replace("\\", "/").lstrip("./")
        if cand not in matched_files and not any(cand.startswith(p) for p in _IGNORED_PREFIXES):
            matched_files.append(cand)
        if len(matched_files) >= 3:
            break

    if not matched_files:
        return {}

    lines = ["[Buddhi Graph Context]"]
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.03)
        try:
            for fp in matched_files:
                rows = conn.execute(
                    """
                    SELECT n.name, n.community_id,
                        (SELECT COUNT(*) FROM edges e WHERE e.target_id = n.id AND e.kind='calls'),
                        (SELECT COUNT(*) FROM edges e WHERE e.source_id = n.id AND e.kind='calls')
                    FROM nodes n
                    WHERE n.file_path = ? AND n.kind IN ('class','function','method')
                    LIMIT 3
                    """,
                    (fp,),
                ).fetchall()
                if rows:
                    sym_str = ", ".join(f"{r[0]}(in:{r[2]}/out:{r[3]})" for r in rows)
                    comm = f"c{rows[0][1]}" if rows[0][1] is not None else "?"
                    lines.append(f"- {fp} [{comm}]: {sym_str}")
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return {}

    if len(lines) == 1:
        return {}
    if streak >= 2:
        lines.append("Tip: Call `buddhi_get_context(query)` instead of repeated grep loops.")
    hint = "\n".join(lines)[:_MAX_CONTEXT_CHARS]
    _log_metric_event(
        action="post_tool_use",
        hook_type="post_grep_find",
        repo_root=root,
        session_id=session_id,
        query_text=",".join(matched_files),
        result_count=len(matched_files),
        est_tokens=_estimate_tokens(hint),
        duration_ms=(time.perf_counter_ns() - t0) / 1_000_000.0,
        tool_name=tool_name,
    )
    return {"additionalContext": hint}


def _handle_session_start(
    root: Path, db_path: Path | None, payload: dict[str, Any]
) -> dict[str, Any]:
    if not db_path:
        return {}
    built_commit = ""
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=0.03)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'built_at_commit'").fetchone()
            if row and row[0]:
                built_commit = str(row[0])
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return {}
    head_file = root / ".git" / "HEAD"
    if not built_commit or not head_file.is_file():
        return {}
    try:
        content = head_file.read_text(encoding="utf-8").strip()
        git_head = (
            (root / ".git" / content[4:].strip()).read_text(encoding="utf-8").strip()
            if content.startswith("ref:")
            else content
        )
        if git_head and git_head != built_commit:
            return {
                "additionalContext": (
                    f"[Buddhi Graph] tree-graph.db built at {built_commit[:8]} "
                    f"(HEAD {git_head[:8]}). Run `buddhi sync` to refresh."
                )
            }
    except OSError:
        pass
    return {}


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
    tool_name = str(payload.get("tool_name", "")).strip().lower()

    if event_name == "PostToolUse" or (event_name == "" and tool_name in _GREP_TOOLS and "tool_output" in payload):
        res = _handle_post_tool_use(root, db_path, payload)
    elif event_name == "SessionStart" or ("session_id" in payload and "tool_name" not in payload):
        res = _handle_session_start(root, db_path, payload)
    else:
        res = _handle_pre_tool_use(root, db_path, payload)

    print(json.dumps(res))


if __name__ == "__main__":
    main()
