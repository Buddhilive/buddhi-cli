"""Shared pytest fixtures for ``tests/core/``."""

from __future__ import annotations

import importlib.util
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from buddhi.graph.model import (
    CALLS,
    CLASS,
    CONTAINS,
    DIRECTORY,
    EXTERNAL,
    FILE,
    FUNCTION,
    IMPORTS,
    INHERITS,
    METHOD,
    MODULE,
    CodeGraph,
    GraphEdge,
    GraphNode,
    dir_node_id,
    external_node_id,
    file_node_id,
    symbol_node_id,
)
from buddhi.persist.sqlite_writer import write_sqlite

if TYPE_CHECKING:
    from buddhi.core.db import CoreDatabase
    from buddhi.core.embeddings import EmbeddingProvider

HAS_SQLITE_VEC = importlib.util.find_spec("sqlite_vec") is not None

requires_sqlite_vec = pytest.mark.skipif(
    not HAS_SQLITE_VEC,
    reason="requires optional extra buddhi-ai[core] (sqlite-vec)",
)


@pytest.fixture
def core_db(tmp_path: Path) -> Iterator[CoreDatabase]:
    if not HAS_SQLITE_VEC:
        pytest.skip("requires optional extra buddhi-ai[core] (sqlite-vec)")
    from buddhi.core.db import CoreDatabase

    db = CoreDatabase(tmp_path, embedding_dim=768)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def core_db_384(tmp_path: Path) -> Iterator[CoreDatabase]:
    if not HAS_SQLITE_VEC:
        pytest.skip("requires optional extra buddhi-ai[core] (sqlite-vec)")
    from buddhi.core.db import CoreDatabase

    db = CoreDatabase(tmp_path / "ws384", embedding_dim=384)
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def deterministic_embedder() -> EmbeddingProvider:
    from buddhi.core.embeddings import HashTFIDFEmbeddingProvider

    return HashTFIDFEmbeddingProvider(dimension=768)


@pytest.fixture
def sample_tree_graph_db(tmp_path: Path) -> Path:
    """Write a real Schema v2 ``.buddhi/graphs/tree-graph.db`` for sync tests."""
    graphs_dir = tmp_path / ".buddhi" / "graphs"
    graphs_dir.mkdir(parents=True, exist_ok=True)
    db_path = graphs_dir / "tree-graph.db"

    graph = CodeGraph(built_at_commit="abc123")
    d_src = dir_node_id("src")
    f_app = file_node_id("src/app.py")
    f_base = file_node_id("src/base.py")
    m_mod = symbol_node_id(MODULE, "src/app.py", "app")
    c_base = symbol_node_id(CLASS, "src/base.py", "BaseService")
    c_sub = symbol_node_id(CLASS, "src/app.py", "AppService")
    fn_run = symbol_node_id(FUNCTION, "src/app.py", "run")
    meth_exec = symbol_node_id(METHOD, "src/app.py", "AppService.execute")
    ext_os = external_node_id("os")

    for node in [
        GraphNode(id=d_src, kind=DIRECTORY, name="src", qualified_name="src"),
        GraphNode(
            id=f_app,
            kind=FILE,
            name="app.py",
            qualified_name="src/app.py",
            file_path="src/app.py",
            language="python",
            parent_id=d_src,
        ),
        GraphNode(
            id=f_base,
            kind=FILE,
            name="base.py",
            qualified_name="src/base.py",
            file_path="src/base.py",
            language="python",
            parent_id=d_src,
        ),
        GraphNode(
            id=m_mod,
            kind=MODULE,
            name="app",
            qualified_name="app",
            file_path="src/app.py",
            language="python",
            start_line=1,
            end_line=40,
            parent_id=f_app,
        ),
        GraphNode(
            id=c_base,
            kind=CLASS,
            name="BaseService",
            qualified_name="BaseService",
            file_path="src/base.py",
            language="python",
            start_line=1,
            end_line=12,
            parent_id=f_base,
            signature="class BaseService:",
            snippet="class BaseService:\n    pass",
        ),
        GraphNode(
            id=c_sub,
            kind=CLASS,
            name="AppService",
            qualified_name="AppService",
            file_path="src/app.py",
            language="python",
            start_line=5,
            end_line=25,
            parent_id=f_app,
            signature="class AppService(BaseService):",
            snippet="class AppService(BaseService):\n    def execute(self): ...",
        ),
        GraphNode(
            id=meth_exec,
            kind=METHOD,
            name="execute",
            qualified_name="AppService.execute",
            file_path="src/app.py",
            language="python",
            start_line=8,
            end_line=18,
            parent_id=c_sub,
            signature="def execute(self) -> None:",
            snippet="def execute(self) -> None:\n    return None",
        ),
        GraphNode(
            id=fn_run,
            kind=FUNCTION,
            name="run",
            qualified_name="run",
            file_path="src/app.py",
            language="python",
            start_line=28,
            end_line=35,
            parent_id=f_app,
            signature="def run() -> None:",
            snippet="def run() -> None:\n    AppService().execute()",
        ),
        GraphNode(
            id=ext_os,
            kind=EXTERNAL,
            name="os",
            qualified_name="os",
            external=True,
        ),
    ]:
        graph.nodes[node.id] = node

    graph.edges.extend(
        [
            GraphEdge(source=f_app, target=f_base, kind=IMPORTS, context="import"),
            GraphEdge(source=c_sub, target=c_base, kind=INHERITS, context="inherit"),
            GraphEdge(source=fn_run, target=meth_exec, kind=CALLS, context="call"),
            GraphEdge(source=f_app, target=c_sub, kind=CONTAINS, context="contains"),
            GraphEdge(source=f_app, target=ext_os, kind=IMPORTS, context="import"),
        ]
    )

    write_sqlite(graph, db_path, root_path=str(tmp_path))
    return db_path


@pytest.fixture
def sample_capabilities_workspace(tmp_path: Path) -> Path:
    """Create sample ``.agents/skills/`` and ``.agents/agents/`` files."""
    skill_dir = tmp_path / ".agents" / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo-skill\n"
        "description: Demonstrates skill indexing into core.db.\n"
        "---\n\n"
        "# Demo Skill\n\nDetailed instructions for the demo skill.\n",
        encoding="utf-8",
    )

    agents_dir = tmp_path / ".agents" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "demo-agent.md").write_text(
        "---\n"
        "name: demo-agent\n"
        "description: Demonstrates agent indexing into core.db.\n"
        "---\n\n"
        "# Demo Agent\n\nRole instructions.\n",
        encoding="utf-8",
    )
    return tmp_path
