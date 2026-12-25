"""Data models for Buddhi DuckDB invocation metrics."""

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
    """One recorded MCP tool or CLI command invocation."""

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
            est_tokens=int(data.get("est_tokens") or 0),
            duration_ms=float(data.get("duration_ms") or 0.0),
            status=str(data.get("status") or "ok"),
            error_code=str(data["error_code"]) if data.get("error_code") is not None else None,
            metadata=parsed_meta,
        )
