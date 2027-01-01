"""Data models for Buddhi DuckDB invocation and token-saving metrics."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def is_duckdb_available() -> bool:
    """Return True if the optional `duckdb` package is importable."""
    try:
        import duckdb  # noqa: F401

        return True
    except ImportError:
        return False


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class MetricEvent:
    """One recorded MCP tool, CLI command, or hook invocation."""

    source: str
    tool_or_cmd: str
    session_id: str
    repo_id: str = ""
    action: str | None = None
    query_text: str | None = None
    result_count: int = 0
    est_tokens: int = 0
    duration_ms: float = 0.0
    status: str = "ok"
    error_code: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    scorer_backend: str | None = None
    tokens_returned: int = 0
    baseline_raw_tokens: int = 0
    tokens_saved: int = 0
    hook_type: str | None = None
    event_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    ts: str = field(default_factory=utc_now_iso)

    @property
    def metadata_json(self) -> str:
        return json.dumps(self.metadata, separators=(",", ":")) if self.metadata else "{}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "ts": self.ts,
            "session_id": self.session_id,
            "repo_id": self.repo_id,
            "source": self.source,
            "tool_or_cmd": self.tool_or_cmd,
            "action": self.action,
            "query_text": self.query_text,
            "result_count": self.result_count,
            "est_tokens": self.est_tokens,
            "duration_ms": round(self.duration_ms, 3),
            "status": self.status,
            "error_code": self.error_code,
            "metadata_json": self.metadata_json,
            "scorer_backend": self.scorer_backend,
            "tokens_returned": self.tokens_returned,
            "baseline_raw_tokens": self.baseline_raw_tokens,
            "tokens_saved": self.tokens_saved,
            "hook_type": self.hook_type,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MetricEvent:
        raw_meta = data.get("metadata_json") or data.get("metadata") or {}
        if isinstance(raw_meta, str):
            try:
                parsed_meta = json.loads(raw_meta)
            except json.JSONDecodeError:
                parsed_meta = {}
        elif isinstance(raw_meta, dict):
            parsed_meta = raw_meta
        else:
            parsed_meta = {}

        est = int(data.get("est_tokens") or 0)
        tok_ret = int(data.get("tokens_returned") or est)
        base_tok = int(data.get("baseline_raw_tokens") or 0)
        saved = int(data.get("tokens_saved") or max(0, base_tok - tok_ret))

        return cls(
            event_id=str(data.get("event_id") or uuid.uuid4().hex),
            ts=str(data.get("ts") or utc_now_iso()),
            session_id=str(data.get("session_id") or ""),
            repo_id=str(data.get("repo_id") or ""),
            source=str(data.get("source") or "mcp"),
            tool_or_cmd=str(data.get("tool_or_cmd") or ""),
            action=str(data["action"]) if data.get("action") is not None else None,
            query_text=str(data["query_text"]) if data.get("query_text") is not None else None,
            result_count=int(data.get("result_count") or 0),
            est_tokens=est,
            duration_ms=float(data.get("duration_ms") or 0.0),
            status=str(data.get("status") or "ok"),
            error_code=str(data["error_code"]) if data.get("error_code") is not None else None,
            metadata=parsed_meta,
            scorer_backend=(
                str(data["scorer_backend"]) if data.get("scorer_backend") is not None else None
            ),
            tokens_returned=tok_ret,
            baseline_raw_tokens=base_tok,
            tokens_saved=saved,
            hook_type=str(data["hook_type"]) if data.get("hook_type") is not None else None,
        )
