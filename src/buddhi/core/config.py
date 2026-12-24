"""Runtime configuration and safety bounds for BuddhiAI CLI v2.0.0."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# Safety caps enforced on capability mutations & embedded resources
MAX_RESOURCES_PER_CAPABILITY = 20
MAX_SINGLE_RESOURCE_BYTES = 128 * 1024
MAX_BODY_BYTES = 256 * 1024
MAX_TOTAL_CAPABILITY_BYTES = 512 * 1024
MAX_EDGES_PER_CAPABILITY = 32
MAX_TRAVERSAL_DEPTH = 4
MAX_EMBEDDING_RESPONSE_BYTES = 1024 * 1024

# Retrieval defaults
DEFAULT_WRRF_K = 60
DEFAULT_DTDR_DECAY = 0.75
DEFAULT_DISCOVERY_TOP_K = 8
DEFAULT_DISCOVERY_BUDGET = 800
DEFAULT_LOAD_BUDGET = 4000

# Legacy SDD skills purged by the migrator only when file hash matches bundled copy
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

# Legacy SDD templates purged by the migrator only when file hash matches bundled copy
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

# Canonical workflow phases aligned with Antigravity built-in Plan & Grill-me flows
CANONICAL_PHASES: tuple[str, ...] = ("plan", "grill", "build", "verify", "review")

# Compatibility aliases (including one-release mapping for legacy SDD phase names)
PHASE_ALIASES: dict[str, str] = {
    "grill-me": "grill",
    "grillme": "grill",
    "specify": "plan",
    "spec-plan": "plan",
    "spec-tasks": "plan",
    "tasks": "plan",
    "implement": "build",
    "close": "review",
    "close-spec": "review",
}


def normalize_phase(phase: str | None) -> str | None:
    """Normalize a phase string or command name to canonical Antigravity phase vocabulary."""
    if phase is None:
        return None
    cleaned = phase.strip().lower().lstrip("/")
    if not cleaned:
        return None
    return PHASE_ALIASES.get(cleaned, cleaned)

# Default LiteRT-LM Serve embedding settings (user-run local server)
DEFAULT_LITERT_BASE_URL = "http://127.0.0.1:8080"
DEFAULT_LITERT_MODEL = "embeddinggemma-2"
DEFAULT_LITERT_CONNECT_TIMEOUT = 0.5
DEFAULT_LITERT_READ_TIMEOUT = 1.5


@dataclass(slots=True)
class BuddhiConfig:
    """Resolved runtime settings from environment variables."""

    buddhi_home: Path
    capabilities_db: Path
    embeddings_enabled: bool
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
    global_db: Path | None = None,
    enable_embeddings: bool | None = None,
    metrics_db: Path | None = None,
    enable_metrics: bool | None = None,
) -> BuddhiConfig:
    """Load runtime config from env vars with optional explicit overrides."""
    env_home = os.environ.get("BUDDHI_HOME")
    buddhi_home = Path(env_home).expanduser() if env_home else Path.home() / ".buddhi"

    if global_db is not None:
        cap_db = global_db.expanduser().resolve()
    elif os.environ.get("BUDDHI_CAPABILITIES_DB"):
        cap_db = Path(os.environ["BUDDHI_CAPABILITIES_DB"]).expanduser().resolve()
    else:
        cap_db = (buddhi_home / "capabilities.db").resolve()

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

    if enable_embeddings is not None:
        emb_enabled = enable_embeddings
    else:
        emb_enabled = os.environ.get("BUDDHI_EMBEDDINGS", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

    return BuddhiConfig(
        buddhi_home=buddhi_home.resolve(),
        capabilities_db=cap_db,
        embeddings_enabled=emb_enabled,
        litert_base_url=os.environ.get("BUDDHI_LITERT_URL", DEFAULT_LITERT_BASE_URL).strip(),
        litert_model=os.environ.get("BUDDHI_LITERT_MODEL", DEFAULT_LITERT_MODEL).strip(),
        litert_connect_timeout=DEFAULT_LITERT_CONNECT_TIMEOUT,
        litert_read_timeout=DEFAULT_LITERT_READ_TIMEOUT,
        metrics_db=met_db,
        metrics_spool=met_spool,
        metrics_enabled=met_enabled,
        metrics_retention_days=met_retention,
    )
