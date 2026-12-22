"""Domain models for the Unified Capability Subgraph & State Gating engine."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

CapabilityKind = Literal["tool", "skill", "rule", "workflow", "agent_preset", "mcp_server"]
CapabilityScope = Literal["builtin", "global", "workspace"]
CapabilitySource = Literal["filesystem", "database", "mcp_introspection", "builtin"]
CapabilityStatus = Literal["active", "unavailable", "disabled", "error"]
EdgeRelation = Literal[
    "owns",
    "requires_skill",
    "requires_agent",
    "depends_on",
    "applies_to_path",
    "co_occurs_with",
    "gated_by",
]
EdgeOrigin = Literal["explicit", "learned"]
TraceOutcome = Literal["success", "error", "gated", "timeout"]
TraceEventKind = Literal["invoke", "hydrate"]
RiskLevel = Literal["read_only", "mutating_workspace", "high_risk", "hard_deny"]

VALID_CAPABILITY_KINDS: frozenset[str] = frozenset(
    {"tool", "skill", "rule", "workflow", "agent_preset", "mcp_server"}
)
VALID_EDGE_RELATIONS: frozenset[str] = frozenset(
    {
        "owns",
        "requires_skill",
        "requires_agent",
        "depends_on",
        "applies_to_path",
        "co_occurs_with",
        "gated_by",
    }
)
ALLOWED_PHASES: tuple[str, ...] = ("plan", "edit", "verify", "review", "deploy", "done")


class GatePolicy(BaseModel):
    """State-gating preconditions and safety annotations for a capability."""

    required_phases: list[str] = Field(default_factory=list)
    required_completed: list[str] = Field(default_factory=list)
    path_globs: list[str] = Field(default_factory=list)
    access_scope: Literal["workspace", "global", "system"] = "workspace"
    mandatory: bool = False
    requires_approval: bool = False
    risk_level: RiskLevel | None = None
    read_only_hint: bool | None = None
    destructive_hint: bool | None = None


class GateDecision(BaseModel):
    """Result of evaluating a GatePolicy against live SessionState."""

    allowed: bool
    unmet_preconditions: list[str] = Field(default_factory=list)
    reason: str = ""


class CapabilityNode(BaseModel):
    """Unified graph record representing any retrievable capability."""

    id: str
    kind: CapabilityKind
    name: str
    canonical_key: str
    scope: CapabilityScope = "workspace"
    workspace_root: str = ""
    source: CapabilitySource = "filesystem"
    source_uri: str | None = None
    summary_tier1: str = ""
    payload_tier2: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    gate_policy: GatePolicy = Field(default_factory=GatePolicy)
    metadata: dict[str, Any] = Field(default_factory=dict)
    token_cost_tier1: int = Field(default=0, ge=0)
    token_cost_tier2: int = Field(default=0, ge=0)
    version: int = Field(default=1, ge=1)
    version_hash: str = ""
    enabled: bool = True
    status: CapabilityStatus = "active"
    created_at: str = ""
    updated_at: str = ""


class CapabilityEdge(BaseModel):
    """Directed typed relationship between two CapabilityNode records."""

    source_id: str
    target_id: str
    relation: EdgeRelation
    weight: float = Field(default=1.0, ge=0.0)
    origin: EdgeOrigin = "explicit"
    metadata: dict[str, Any] = Field(default_factory=dict)
    updated_at: str = ""


class SessionState(BaseModel):
    """Server-managed per-session workflow state used by StateGatingEngine."""

    session_id: str
    workspace: str = ""
    phase: str = "plan"
    active_files: list[str] = Field(default_factory=list)
    completed_capabilities: list[str] = Field(default_factory=list)
    hydrated_ids: list[str] = Field(default_factory=list)
    promoted_ids: list[str] = Field(default_factory=list)
    token_budget: int = Field(default=1500, gt=0)
    last_capability_id: str | None = None
    updated_at: str = ""


class InvocationTrace(BaseModel):
    """Local telemetry event powering DTDR co-occurrence transition weights."""

    trace_id: str
    session_id: str
    event_kind: TraceEventKind = "invoke"
    prev_capability_id: str | None = None
    capability_id: str
    phase: str = ""
    outcome: TraceOutcome
    latency_ms: int = Field(default=0, ge=0)
    error_code: str | None = None
    created_at: str = ""


class Tier1Stub(BaseModel):
    """Compressed capability summary returned by capability_retrieve."""

    id: str
    kind: CapabilityKind
    name: str
    canonical_key: str
    summary: str
    parent_id: str | None = None
    score: float = 0.0
    token_cost_tier1: int = 0
    token_cost_tier2: int = 0
    gate_allowed: bool = True
    gate_reason: str = ""
    version_hash: str = ""
    source: CapabilitySource = "filesystem"
    scope: CapabilityScope = "workspace"
    origin_reason: str = "match"


class Tier2Payload(BaseModel):
    """Full capability payload returned on demand by capability_hydrate."""

    id: str
    kind: CapabilityKind
    name: str
    canonical_key: str
    summary: str
    payload: str
    input_schema: dict[str, Any] = Field(default_factory=dict)
    gate_policy: GatePolicy = Field(default_factory=GatePolicy)
    version: int = 1
    version_hash: str = ""
    token_cost_tier2: int = 0
    status: CapabilityStatus = "active"


class RetrievalQuery(BaseModel):
    """Input parameters for capability subgraph retrieval."""

    intent: str
    session_id: str | None = None
    workspace: str | None = None
    active_files: list[str] = Field(default_factory=list)
    kinds: list[CapabilityKind] | None = None
    top_k: int = Field(default=12, ge=1, le=50)
    token_budget: int = Field(default=1500, ge=64, le=32000)
    max_depth: int = Field(default=1, ge=0, le=2)
    include_locked: bool = False


class RetrievalSubgraph(BaseModel):
    """Budgeted Tier-1 subgraph returned by capability_retrieve."""

    nodes: list[Tier1Stub] = Field(default_factory=list)
    edges: list[CapabilityEdge] = Field(default_factory=list)
    mandatory_rules: list[Tier1Stub] = Field(default_factory=list)
    locked_nodes: list[Tier1Stub] = Field(default_factory=list)
    budget_limit: int = 0
    budget_used: int = 0
    omitted_count: int = 0
    phase: str = "plan"


class ExplainEntry(BaseModel):
    """Score breakdown for a single candidate during explain-retrieval."""

    id: str
    kind: CapabilityKind
    name: str
    fts_rank: int | None = None
    vector_rank: int | None = None
    vector_score: float = 0.0
    wrrf_score: float = 0.0
    dtdr_boost: float = 0.0
    final_score: float = 0.0
    gate_allowed: bool = True
    gate_reason: str = ""
    included: bool = False
    inclusion_reason: str = ""


class ExplainReport(BaseModel):
    """Diagnostic breakdown returned by explain_retrieval / CLI inspect."""

    intent: str
    sanitized_fts_query: str
    provider: str
    phase: str
    budget_limit: int
    budget_used: int
    omitted_count: int
    entries: list[ExplainEntry] = Field(default_factory=list)


class DbCapabilityInput(BaseModel):
    """Input payload for creating or updating a database-backed capability."""

    kind: CapabilityKind
    name: str
    scope: CapabilityScope = "workspace"
    summary_tier1: str
    payload_tier2: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)
    gate_policy: GatePolicy = Field(default_factory=GatePolicy)
    metadata: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    edges: list[tuple[str, EdgeRelation]] = Field(default_factory=list)
    attachments: list[str] = Field(default_factory=list)


class SyncReport(BaseModel):
    """Summary returned after filesystem/MCP capability graph synchronization."""

    nodes_upserted: int = 0
    nodes_unchanged: int = 0
    nodes_removed: int = 0
    edges_upserted: int = 0
    mcp_servers_ok: int = 0
    mcp_servers_unavailable: int = 0
    conflicts: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
