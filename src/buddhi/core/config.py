"""Runtime configuration and constants for BuddhiAI CLI v3.0.0."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Native Google Antigravity slash commands that Buddhi must never shadow as skills
RESERVED_NATIVE_COMMANDS: frozenset[str] = frozenset({"plan", "grill-me"})

# Stale rules removed automatically by `buddhi init` when upgrading from older versions
STALE_RULES: frozenset[str] = frozenset({"buddhi-mcp.md"})

# Preserved skills installed by `buddhi init`
PRESERVED_SKILLS: frozenset[str] = frozenset({"a11y"})

# Managed hook scripts installed by `buddhi init`
MANAGED_HOOKS: frozenset[str] = frozenset({"graph_context.py"})


@dataclass(slots=True)
class BuddhiConfig:
    """Resolved runtime settings from environment variables."""

    buddhi_home: Path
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
        metrics_db=met_db,
        metrics_spool=met_spool,
        metrics_enabled=met_enabled,
        metrics_retention_days=met_retention,
    )
