"""E2E benchmark: lazy tool attention saves >=70% schema tokens (Phase 5 / US1)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from conftest import requires_sqlite_vec

from buddhi.core.context_manager import HeuristicTokenCounter
from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
from buddhi.core.graph_sync import sync_capabilities_to_core
from buddhi.core.tool_attention import ToolVectorStore
from buddhi.mcp.tools.attention import execute_attention_route, execute_load_schema

_MIN_CAPABILITY_NODES = 30
_MIN_REDUCTION_RATIO = 0.70
_REPO_ROOT = Path(__file__).resolve().parents[2]


def _synthetic_tools(count: int) -> list[dict[str, Any]]:
    """Build deterministic verbose tool schemas so the catalog always has >=30 nodes."""
    templates = [
        ("code_search", "Search repository symbols and call graph neighborhoods"),
        ("read_symbol", "Read AST-pruned source code for a symbol or file range"),
        ("run_verify", "Execute deterministic test or lint verification command"),
        ("check_a11y", "Audit frontend templates against WCAG 2.2 AA rules"),
        ("check_contrast", "Compute foreground/background contrast ratios"),
        ("memory_recall", "Recall prior architectural decisions and notes"),
        ("delegate_goal", "Delegate bounded fix task to local Gemma 4 E4B runner"),
        ("diff_preview", "Generate unified git diff preview for target files"),
        ("graph_cycles", "Detect circular import chains in the code graph"),
        ("blast_radius", "Compute transitive callers impacted by modified files"),
    ]
    tools: list[dict[str, Any]] = []
    for idx in range(count):
        base_name, base_desc = templates[idx % len(templates)]
        name = f"{base_name}_{idx:02d}"
        tools.append(
            {
                "name": name,
                "description": f"{base_desc} (variant {idx})",
                "inputSchema": {
                    "type": "object",
                    "description": (
                        f"Detailed schema contract for {name}. "
                        "Validates workspace path boundaries, output format, "
                        "timeout controls, and structured diagnostics."
                    ),
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Primary search or command query input.",
                        },
                        "target_paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Relative workspace paths allowed for this call.",
                        },
                        "max_results": {
                            "type": "integer",
                            "default": 10,
                            "description": "Upper bound on returned items or diagnostic entries.",
                        },
                        "format": {
                            "type": "string",
                            "enum": ["json", "markdown", "compact"],
                            "default": "json",
                            "description": "Serialization format for tool responses.",
                        },
                    },
                    "required": ["query"],
                },
            }
        )
    return tools


@requires_sqlite_vec
@pytest.mark.parametrize(
    "query",
    [
        "search repository symbols call graph",
        "accessibility WCAG contrast audit frontend",
        "delegate bounded fix task verify command",
    ],
)
def test_lazy_attention_achieves_at_least_70_percent_token_savings(
    tmp_path: Path, query: str
) -> None:
    from buddhi.core.db import CoreDatabase

    counter = HeuristicTokenCounter()
    provider = HashTFIDFEmbeddingProvider(dimension=768)

    with CoreDatabase(tmp_path, embedding_dim=768) as db:
        # Sync real repository skills + registered MCP tools first.
        sync_capabilities_to_core(_REPO_ROOT, db)

        existing_count = int(
            db.conn.execute(
                "SELECT COUNT(*) FROM graph_nodes WHERE kind IN ('tool', 'skill')"
            ).fetchone()[0]
        )
        if existing_count < _MIN_CAPABILITY_NODES:
            needed = _MIN_CAPABILITY_NODES - existing_count
            sync_capabilities_to_core(
                _REPO_ROOT, db, mcp_tools=_synthetic_tools(needed)
            )

        rows = db.conn.execute(
            "SELECT id, name, summary, payload_json FROM graph_nodes "
            "WHERE kind IN ('tool', 'skill') ORDER BY id"
        ).fetchall()
        assert len(rows) >= _MIN_CAPABILITY_NODES

        store = ToolVectorStore(db, provider)
        for row in rows:
            store.upsert_node_embedding(
                str(row["id"]), f"{row['name']} {row['summary']}"
            )

        eager_payload = [
            {
                "id": str(row["id"]),
                "name": str(row["name"]),
                "summary": str(row["summary"]),
                "payload": json.loads(str(row["payload_json"])),
            }
            for row in rows
        ]
        eager_tokens = counter.count(json.dumps(eager_payload, ensure_ascii=False))

    # Phase 1: compact routing (top_k=3) must omit payload_json and full SKILL.md bodies.
    routed_raw = execute_attention_route(query, top_k=3, root_path=tmp_path)
    routed = json.loads(routed_raw)
    assert isinstance(routed, list)
    assert 1 <= len(routed) <= 3
    for item in routed:
        assert "payload_json" not in item
        assert "content" not in item
        assert "inputSchema" not in item
        assert {
            "id",
            "kind",
            "name",
            "summary",
            "reliability_score",
            "distance",
        } == set(item.keys())

    # Phase 2: load full payload only for top_1 hit.
    top_1_id = str(routed[0]["id"])
    loaded_raw = execute_load_schema([top_1_id], root_path=tmp_path)
    loaded = json.loads(loaded_raw)
    assert list(loaded.keys()) == [top_1_id]

    lazy_tokens = counter.count(routed_raw) + counter.count(loaded_raw)
    reduction = (eager_tokens - lazy_tokens) / eager_tokens
    assert eager_tokens > 0
    assert reduction >= _MIN_REDUCTION_RATIO, (
        f"Expected >= {_MIN_REDUCTION_RATIO:.0%} token reduction for query {query!r}, "
        f"got {reduction:.1%} (eager={eager_tokens}, lazy={lazy_tokens}, nodes={len(rows)})"
    )
