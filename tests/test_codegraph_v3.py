"""Tests for Code Graph v3: schema, extraction, linker, Louvain, incremental & MCP."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from buddhi.codegraph.analyze import run_graph_action
from buddhi.codegraph.builder import build_code_graph, detect_dirty_files
from buddhi.codegraph.registry import list_projects
from buddhi.codegraph.search import search_code
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path
from buddhi.core.tokens import estimate_tokens
from buddhi.mcp.tools_code import exec_buddhi_graph, exec_buddhi_search


def _create_sample_repo(root: Path) -> Path:
    (root / "src" / "app").mkdir(parents=True)
    (root / "tests").mkdir(parents=True)

    (root / "src" / "app" / "models.py").write_text(
        """
from enum import Enum
from typing import Protocol

class Role(Enum):
    ADMIN = "admin"
    USER = "user"

class Repository(Protocol):
    def get_user(self, user_id: str) -> dict: ...

class UserService:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def fetch_profile(self, user_id: str) -> dict:
        if not user_id:
            raise ValueError("missing id")
        return self.load_from_repo(user_id)

    def load_from_repo(self, user_id: str) -> dict:
        return self.repo.get_user(user_id)
""".lstrip(),
        encoding="utf-8",
    )

    (root / "src" / "app" / "api.py").write_text(
        """
from app.models import Role, UserService
import httpx

class FakeApp:
    def get(self, path: str):
        def dec(fn):
            return fn
        return dec

app = FakeApp()

@app.get("/users")
async def list_users(service: UserService, role: Role):
    res = await httpx.get("https://example.com/users")
    return service.fetch_profile("1"), res
""".lstrip(),
        encoding="utf-8",
    )

    (root / "src" / "app" / "client.ts").write_text(
        """
import { helper } from "./util";

export interface ClientConfig {
  baseUrl: string;
}

export class ApiClient {
  fetchAll() {
    return helper();
  }
}

export async function runClient() {
  return fetch("/users");
}
""".lstrip(),
        encoding="utf-8",
    )

    (root / "src" / "app" / "util.ts").write_text(
        """
export function helper() {
  return 42;
}
""".lstrip(),
        encoding="utf-8",
    )

    (root / "tests" / "test_models.py").write_text(
        """
from app.models import UserService

def test_fetch_profile():
    assert UserService is not None
""".lstrip(),
        encoding="utf-8",
    )
    return root


def test_build_schema_v3_and_communities(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    summary = build_code_graph(repo, include_git_history=False, register=False)
    assert summary["mode"] == "full"
    assert summary["files_parsed"] == 5
    assert summary["nodes"] >= 10
    assert summary["edges"] >= 10
    assert summary["communities"] >= 1

    store = CodeGraphStore(Path(summary["db_path"]))
    stats = store.stats()
    assert stats["schema_version"] == 3
    assert stats["db_exists"] is True

    schema = store.schema_summary()
    nk = schema["node_kinds"]
    ek = schema["edge_kinds"]
    for expected in ("project", "folder", "file", "module", "class", "interface", "enum", "route"):
        assert expected in nk, f"missing node kind {expected} in {nk}"
    for expected in ("contains", "defines", "imports", "calls", "http_calls", "tests", "member_of"):
        assert expected in ek, f"missing edge kind {expected} in {ek}"

    comms = store.list_communities()
    assert len(comms) >= 1
    assert comms[0]["node_count"] >= 2
    assert comms[0]["hub_node_id"] is not None


def test_incremental_refresh_and_deletion(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    db = code_graph_db_path(repo)

    s1 = build_code_graph(repo, db_path=db, include_git_history=False, register=False)
    assert s1["mode"] == "full"

    # Unchanged repo -> up_to_date
    s2 = build_code_graph(repo, db_path=db, include_git_history=False, register=False)
    assert s2["mode"] == "up_to_date"
    assert s2["files_parsed"] == 0

    # Modify one file -> incremental parse of 1 file
    util_ts = repo / "src" / "app" / "util.ts"
    util_ts.write_text(
        "export function helper() { return 1; }\nexport function extraFn() { return 2; }\n",
        encoding="utf-8",
    )
    dirty = detect_dirty_files(repo, db)
    assert dirty["dirty_count"] == 1
    assert "src/app/util.ts" in dirty["modified"]

    s3 = build_code_graph(repo, db_path=db, include_git_history=False, register=False)
    assert s3["mode"] == "incremental"
    assert s3["files_parsed"] == 1

    store = CodeGraphStore(db)
    assert store.find_symbol("extraFn") is not None

    # Delete that file -> node is purged
    util_ts.unlink()
    s4 = build_code_graph(repo, db_path=db, include_git_history=False, register=False)
    assert s4["mode"] == "incremental"
    assert s4["files_deleted"] == 1
    assert store.find_symbol("extraFn") is None


def test_traversal_call_path_and_architecture(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    db = code_graph_db_path(repo)
    build_code_graph(repo, db_path=db, include_git_history=False, register=False)

    bfs = run_graph_action(
        db,
        "traverse_bfs",
        start="fetch_profile",
        edge_kinds=["calls", "async_calls"],
        max_depth=2,
        token_budget=800,
    )
    assert bfs["node_count"] >= 2
    assert "load_from_repo" in bfs["tree"]

    trace = run_graph_action(
        db,
        "trace_call_path",
        start="fetch_profile",
        target="load_from_repo",
        max_depth=3,
    )
    assert trace["path_count"] >= 1
    assert trace["paths"][0][-1]["name"] == "load_from_repo"

    arch_full = run_graph_action(db, "architecture", token_budget=2000)
    assert arch_full["mode"] == "full"
    assert arch_full["budget_exceeded"] is False

    arch_compact = run_graph_action(db, "architecture", token_budget=5)
    assert arch_compact["mode"] == "module_summary"
    assert arch_compact["budget_exceeded"] is True


def test_search_tree_abstention_and_text_fallback(tmp_path: Path) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    db = code_graph_db_path(repo)
    build_code_graph(repo, db_path=db, include_git_history=False, register=False)

    res = search_code(db, "fetch_profile", mode="graph", k_hops=2, token_budget=800)
    assert res["abstained"] is False
    assert res["count"] >= 1
    assert "fetch_profile" in res["tree"]

    abstained = search_code(db, "zzzz_nonexistent_symbol_xyz", mode="graph")
    assert abstained["abstained"] is True
    assert abstained["count"] == 0

    text_res = search_code(db, "https://example.com/users", mode="text", repo_root=repo)
    assert text_res["mode"] == "text"
    assert text_res["count"] >= 1
    assert text_res["results"][0]["file_path"] == "src/app/api.py"


def test_mcp_auto_build_and_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUDDHI_HOME", str(tmp_path / "buddhi_home"))
    repo = _create_sample_repo(tmp_path / "repo")
    (repo / ".buddhi").mkdir(exist_ok=True)

    # Auto-builds when tree-graph.db does not exist yet
    raw = exec_buddhi_search(query="UserService", cwd=str(repo))
    payload = json.loads(raw)
    assert payload["count"] >= 1
    assert code_graph_db_path(repo).is_file()

    # Global project registry reflects the indexed repo
    projects = list_projects()
    assert len(projects) == 1
    assert projects[0]["db_exists"] is True

    # Delete via registry action
    del_raw = exec_buddhi_graph(
        action="delete_project",
        project=projects[0]["repo_id"],
        cwd=str(repo),
    )
    del_payload = json.loads(del_raw)
    assert del_payload["deleted"] is True
    assert del_payload["db_removed"] is True


def test_bootstrap_rule_stays_within_250_tokens() -> None:
    rule_path = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "buddhi"
        / "assets"
        / "bootstrap"
        / "rules"
        / "buddhi-mcp.md"
    )
    text = rule_path.read_text(encoding="utf-8")
    assert estimate_tokens(text) <= 250


def test_mcp_code_tools_record_tokens_and_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from buddhi.mcp.tools_code import exec_buddhi_read
    from buddhi.metrics import MetricsStore, is_duckdb_available

    if not is_duckdb_available():
        pytest.skip("duckdb extra not installed")

    buddhi_home = tmp_path / "buddhi_home"
    monkeypatch.setenv("BUDDHI_HOME", str(buddhi_home))
    repo = _create_sample_repo(tmp_path / "repo")
    (repo / ".buddhi").mkdir(exist_ok=True)

    exec_buddhi_search(query="UserService", cwd=str(repo))
    exec_buddhi_graph(action="stats", cwd=str(repo))
    exec_buddhi_graph(action="architecture", cwd=str(repo))
    exec_buddhi_read(path="src/app/api.py", start_line=1, end_line=10, cwd=str(repo))

    store = MetricsStore(buddhi_home / "metrics.duckdb")
    tools = {
        (row["tool_or_cmd"], row["action"]): row for row in store.query_tools_cli(days=None)
    }

    assert ("buddhi_search", "") in tools
    assert tools[("buddhi_search", "")]["total_tokens"] > 0

    assert ("buddhi_graph", "stats") in tools
    assert tools[("buddhi_graph", "stats")]["total_tokens"] > 0

    assert ("buddhi_graph", "architecture") in tools
    assert tools[("buddhi_graph", "architecture")]["total_tokens"] > 0

    assert ("buddhi_read", "") in tools
    assert tools[("buddhi_read", "")]["total_tokens"] > 0

    events = json.loads(store.export_events(fmt="json"))
    by_key = {(ev["tool_or_cmd"], ev["action"] or ""): ev for ev in events}
    assert by_key[("buddhi_graph", "stats")]["result_count"] > 0
    assert by_key[("buddhi_read", "")]["result_count"] >= 1
    assert by_key[("buddhi_search", "")]["result_count"] >= 1
