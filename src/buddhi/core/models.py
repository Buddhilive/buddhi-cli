"""Core domain models and contracts for BuddhiAI CLI v2.0.0."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

CapabilityType = Literal["skill", "rule", "workflow", "agent", "tool", "template"]
CAPABILITY_TYPES: tuple[CapabilityType, ...] = (
    "skill",
    "rule",
    "workflow",
    "agent",
    "tool",
    "template",
)

EdgeRelation = Literal[
    "requires_skill",
    "requires_agent",
    "optional_skill",
    "applies_rule",
    "belongs_to_workflow",
    "invokes_tool",
    "transitions_to",
    "supersedes",
]
EDGE_RELATIONS: tuple[EdgeRelation, ...] = (
    "requires_skill",
    "requires_agent",
    "optional_skill",
    "applies_rule",
    "belongs_to_workflow",
    "invokes_tool",
    "transitions_to",
    "supersedes",
)

MANDATORY_RELATIONS: frozenset[str] = frozenset(
    {"requires_skill", "requires_agent", "applies_rule", "belongs_to_workflow"}
)
DAG_CHECK_RELATIONS: frozenset[str] = MANDATORY_RELATIONS | {"supersedes"}
OPTIONAL_HINT_RELATIONS: frozenset[str] = frozenset(
    {"optional_skill", "transitions_to", "invokes_tool"}
)

OriginType = Literal["builtin", "migrated", "user", "agent-staged"]
ORIGIN_TYPES: tuple[OriginType, ...] = ("builtin", "migrated", "user", "agent-staged")


@dataclass(slots=True)
class StatePreconditions:
    """State-gating preconditions evaluated before returning a capability."""

    required_phases: list[str] = field(default_factory=list)
    excluded_phases: list[str] = field(default_factory=list)
    file_globs: list[str] = field(default_factory=list)
    required_prereqs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "required_phases": list(self.required_phases),
            "excluded_phases": list(self.excluded_phases),
            "file_globs": list(self.file_globs),
            "required_prereqs": list(self.required_prereqs),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> StatePreconditions:
        if not data:
            return cls()
        return cls(
            required_phases=[str(x) for x in data.get("required_phases", [])],
            excluded_phases=[str(x) for x in data.get("excluded_phases", [])],
            file_globs=[str(x) for x in data.get("file_globs", [])],
            required_prereqs=[str(x) for x in data.get("required_prereqs", [])],
        )


@dataclass(slots=True)
class CapabilityEdge:
    """Directed typed edge between two CapabilityNode records."""

    source_id: str
    target_id: str
    relation: EdgeRelation
    weight: float = 1.0
    condition: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class CapabilityResource:
    """Embedded reference file stored inside SQLite for a capability."""

    capability_id: str
    rel_path: str
    mime_type: str
    byte_size: int
    content_hash: str
    body: bytes
    updated_at: str = ""


@dataclass(slots=True)
class CapabilityNode:
    """Unified node representing a skill, rule, workflow, agent, tool, or template."""

    id: str
    name: str
    type: CapabilityType
    scope: str
    title: str
    summary: str
    body: str
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    preconditions: StatePreconditions = field(default_factory=StatePreconditions)
    content_hash: str = ""
    estimated_tokens: int = 0
    priority: int = 50
    origin: OriginType = "builtin"
    version: str = "1.0.0"
    enabled: bool = True
    created_at: str = ""
    updated_at: str = ""


@dataclass(slots=True)
class ExecutionState:
    """Active session/request execution context for state gating and DTDR."""

    session_id: str = "default"
    repo_id: str | None = None
    phase: str | None = None
    active_files: list[str] = field(default_factory=list)
    loaded_ids: list[str] = field(default_factory=list)
    recent_outcomes: list[str] = field(default_factory=list)
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "repo_id": self.repo_id,
            "phase": self.phase,
            "active_files": list(self.active_files),
            "loaded_ids": list(self.loaded_ids),
            "recent_outcomes": list(self.recent_outcomes),
            "updated_at": self.updated_at,
        }


@dataclass(slots=True)
class DiscoveryHit:
    """Compact Phase 1 summary hit (never contains full markdown body)."""

    id: str
    type: CapabilityType
    name: str
    scope: str
    title: str
    summary: str
    score: float
    signals: dict[str, float]
    est_tokens: int
    mandatory_deps: list[str] = field(default_factory=list)
    optional_deps: list[str] = field(default_factory=list)
    resource_count: int = 0
    gate_status: str = "pass"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "scope": self.scope,
            "title": self.title,
            "summary": self.summary,
            "score": round(self.score, 6),
            "signals": {k: round(v, 6) for k, v in self.signals.items()},
            "est_tokens": self.est_tokens,
            "mandatory_deps": list(self.mandatory_deps),
            "optional_deps": list(self.optional_deps),
            "resource_count": self.resource_count,
            "gate_status": self.gate_status,
        }


@dataclass(slots=True)
class LoadedCapability:
    """Full Phase 2 capability payload packed within token budget."""

    id: str
    type: CapabilityType
    name: str
    scope: str
    title: str
    summary: str
    priority: int
    hop: int
    est_tokens: int
    truncated: bool
    metadata: dict[str, Any]
    body: str
    resources: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "name": self.name,
            "scope": self.scope,
            "title": self.title,
            "summary": self.summary,
            "priority": self.priority,
            "hop": self.hop,
            "est_tokens": self.est_tokens,
            "truncated": self.truncated,
            "metadata": self.metadata,
            "body": self.body,
            "resources": self.resources,
        }


@dataclass(slots=True)
class SubgraphBundle:
    """Result of Phase 2 bounded subgraph loading."""

    nodes: list[LoadedCapability]
    optional_hints: list[dict[str, Any]]
    budget_requested: int
    budget_used: int
    truncated_count: int
    notice: str | None = None

    def to_dict(self) -> dict[str, Any]:
        budget: dict[str, Any] = {
            "requested": self.budget_requested,
            "used": self.budget_used,
            "truncated_count": self.truncated_count,
        }
        if self.notice:
            budget["notice"] = self.notice
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "optional_hints": list(self.optional_hints),
            "budget": budget,
        }


@dataclass(slots=True)
class MigrationReport:
    """Structured report emitted by `buddhi init` and `--dry-run`."""

    dry_run: bool
    repo_root: str
    repo_scope: str
    global_db: str
    imported: list[dict[str, str]] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    preserved: list[str] = field(default_factory=list)
    skipped_malformed: list[dict[str, str]] = field(default_factory=list)
    skipped_symlinks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "repo_root": self.repo_root,
            "repo_scope": self.repo_scope,
            "global_db": self.global_db,
            "imported": list(self.imported),
            "removed": list(self.removed),
            "preserved": list(self.preserved),
            "skipped_malformed": list(self.skipped_malformed),
            "skipped_symlinks": list(self.skipped_symlinks),
            "warnings": list(self.warnings),
        }
