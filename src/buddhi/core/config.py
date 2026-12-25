"""Runtime configuration and constants for BuddhiAI CLI v2.0.0."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Legacy SDD skills purged by `buddhi init` only when file hash matches bundled copy
LEGACY_SDD_SKILLS: frozenset[str] = frozenset(
    {
        "specify",
        "spec-plan",
        "spec-tasks",
        "implement",
        "verify",
        "review",
        "close-spec",
        "handoff-spec",
    }
)

# Legacy SDD templates purged by `buddhi init` only when file hash matches bundled copy
LEGACY_SDD_TEMPLATES: frozenset[str] = frozenset(
    {
        "agents-template.md",
        "checklist-template.md",
        "plan-template.md",
        "spec-template.md",
        "tasks-template.md",
    }
)

# Native Google Antigravity slash commands that Buddhi must never shadow as skills
RESERVED_NATIVE_COMMANDS: frozenset[str] = frozenset({"plan", "grill-me"})

# Stale rules removed automatically by `buddhi init` when upgrading from older versions
STALE_RULES: frozenset[str] = frozenset({"buddhi-mcp.md"})

# Minimal bootstrap profile (`buddhi init --minimal`): TokenWise, Memory, and Code Graph only
MINIMAL_SKILLS: frozenset[str] = frozenset(
    {
        "tokenwise",
        "memory",
        "okf-context",
        "remember",
        "code-navigation",
        "status",
    }
)

MINIMAL_AGENTS: frozenset[str] = frozenset(
    {
        "terminal-runner.md",
    }
)

MINIMAL_HOOKS: frozenset[str] = frozenset(
    {
        "graph_context.py",
        "tokenwise_hook.py",
    }
)

# Default LiteRT-LM Serve settings (optional local model used by TokenWise evolution)
DEFAULT_LITERT_BASE_URL = "http://127.0.0.1:8080"
DEFAULT_LITERT_MODEL = "gemma-4-E2B-it"
DEFAULT_LITERT_CONNECT_TIMEOUT = 0.5
DEFAULT_LITERT_READ_TIMEOUT = 1.5


@dataclass(slots=True)
class BuddhiConfig:
    """Resolved runtime settings from environment variables."""

    buddhi_home: Path
    litert_base_url: str
    litert_model: str
    litert_connect_timeout: float
    litert_read_timeout: float
    metrics_db: Path
    metrics_spool: Path
    metrics_enabled: bool
    metrics_retention_days: int | None


def load_config(
    *,
    metrics_db: Path | None = None,
    enable_metrics: bool | None = None,
) -> BuddhiConfig:
    """Load runtime config from env vars with optional explicit overrides."""
    env_home = os.environ.get("BUDDHI_HOME")
    buddhi_home = Path(env_home).expanduser() if env_home else Path.home() / ".buddhi"

    if metrics_db is not None:
        met_db = metrics_db.expanduser().resolve()
    elif os.environ.get("BUDDHI_METRICS_DB"):
        met_db = Path(os.environ["BUDDHI_METRICS_DB"]).expanduser().resolve()
    else:
        met_db = (buddhi_home / "metrics.duckdb").resolve()

    met_spool = met_db.parent / "metrics-spool.jsonl"

    if enable_metrics is not None:
        met_enabled = enable_metrics
    else:
        raw_met = os.environ.get("BUDDHI_METRICS", "").strip().lower()
        met_enabled = raw_met not in {"0", "false", "no", "off"}

    raw_ret = os.environ.get("BUDDHI_METRICS_RETENTION_DAYS", "").strip()
    met_retention: int | None = None
    if raw_ret:
        try:
            parsed_ret = int(raw_ret)
            if parsed_ret > 0:
                met_retention = parsed_ret
        except ValueError:
            met_retention = None

    return BuddhiConfig(
        buddhi_home=buddhi_home.resolve(),
        litert_base_url=os.environ.get("BUDDHI_LITERT_URL", DEFAULT_LITERT_BASE_URL).strip(),
        litert_model=os.environ.get("BUDDHI_LITERT_MODEL", DEFAULT_LITERT_MODEL).strip(),
        litert_connect_timeout=DEFAULT_LITERT_CONNECT_TIMEOUT,
        litert_read_timeout=DEFAULT_LITERT_READ_TIMEOUT,
        metrics_db=met_db,
        metrics_spool=met_spool,
        metrics_enabled=met_enabled,
        metrics_retention_days=met_retention,
    )
