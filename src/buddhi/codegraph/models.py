"""Canonical types and dataclasses for Code Graph v3."""

from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = 3

# REQ-2.2 Typed Heterogeneous Property-Graph Node Kinds
NODE_KINDS: frozenset[str] = frozenset(
    {
        "project",
        "package",
        "folder",
        "file",
        "module",
        "class",
        "function",
        "method",
        "interface",
        "enum",
        "type",
        "route",
        "service",
        "table",
        "heading",
        "config",
    }
)

# REQ-2.2 Typed Heterogeneous Property-Graph Edge Kinds
EDGE_KINDS: frozenset[str] = frozenset(
    {
        # Structural nesting
        "contains",
        "defines",
        # Dependencies
        "imports",
        "inherits",
        "implements",
        "decorates",
        "uses_type",
        # Invocations
        "calls",
        "http_calls",
        "async_calls",
        # Side effects
        "throws",
        "reads",
        "writes",
        # Semantic / co-change / partitioning
        "tests",
        "file_changes_with",
        "member_of",
        "config_ref",
    }
)


@dataclass(slots=True)
class ExtractedNode:
    """A typed node extracted from a repository."""

    id: str
    kind: str
    name: str
    qualified_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    parent_id: str | None = None
    signature: str = ""
    snippet: str = ""
    external: bool = False
    community_id: int | None = None


@dataclass(slots=True)
class ExtractedEdge:
    """A directed typed edge with confidence metadata."""

    source_id: str
    target_id: str
    kind: str
    context: str = "contains"
    confidence: str = "EXTRACTED"
    confidence_score: float = 1.0
    resolved: bool = True


@dataclass(slots=True)
class RawCall:
    """Unresolved call site captured during AST extraction."""

    source_id: str
    callee_name: str
    file_path: str
    line_no: int = 0
    is_async: bool = False
    receiver: str | None = None
    is_http: bool = False


@dataclass(slots=True)
class RawImport:
    """Raw import statement captured during AST extraction."""

    source_file_id: str
    file_path: str
    module: str
    symbol: str | None = None
    alias: str | None = None
    is_relative: bool = False


@dataclass(slots=True)
class RawReference:
    """Unresolved type/base/interface/decorator reference captured during extraction."""

    source_id: str
    target_name: str
    kind: str  # inherits | implements | decorates | uses_type
    file_path: str
    line_no: int = 0


@dataclass(slots=True)
class FileHashRecord:
    """Persisted content hash metadata for incremental re-indexing."""

    file_path: str
    content_hash: str
    mtime_ns: int
    size_bytes: int
    language: str


@dataclass(slots=True)
class CommunityInfo:
    """Louvain community summary row."""

    id: int
    label: str
    node_count: int
    cohesion: float
    hub_node_id: str | None
    top_files: list[str] = field(default_factory=list)


@dataclass(slots=True)
class FileExtract:
    """Per-worker in-memory extraction buffer for a single source file."""

    file_path: str = ""
    language: str = ""
    nodes: list[ExtractedNode] = field(default_factory=list)
    edges: list[ExtractedEdge] = field(default_factory=list)
    raw_calls: list[RawCall] = field(default_factory=list)
    raw_imports: list[RawImport] = field(default_factory=list)
    raw_refs: list[RawReference] = field(default_factory=list)
    hash_record: FileHashRecord | None = None
