"""Shared pytest fixtures for BuddhiAI CLI v2.0.0."""

from __future__ import annotations

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from buddhi.capabilities.catalog import seed_global_catalog
from buddhi.capabilities.store import CapabilityStore


@pytest.fixture
def isolated_buddhi_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate `BUDDHI_HOME` and `BUDDHI_CAPABILITIES_DB` per test."""
    home = tmp_path / ".buddhi_home"
    home.mkdir(parents=True, exist_ok=True)
    db_path = home / "capabilities.db"
    monkeypatch.setenv("BUDDHI_HOME", str(home))
    monkeypatch.setenv("BUDDHI_CAPABILITIES_DB", str(db_path))
    monkeypatch.delenv("BUDDHI_EMBEDDINGS", raising=False)
    return home


@pytest.fixture
def seeded_store(isolated_buddhi_home: Path) -> CapabilityStore:
    """Create and seed a fresh global CapabilityStore with the v2.0.0 catalog."""
    store = CapabilityStore(isolated_buddhi_home / "capabilities.db")
    seed_global_catalog(store)
    return store


@pytest.fixture
def v1_1_0_repo(tmp_path: Path) -> Path:
    """Build a synthetic legacy v1.1.0 repo mirroring the real `.agents/` tree."""
    real_agents = Path(__file__).resolve().parent.parent / ".agents"
    repo = tmp_path / "legacy_repo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (repo / "sample.py").write_text("class Greeter:\n    def hello(self):\n        return 'hi'\n")

    agents_dst = repo / ".agents"
    shutil.copytree(real_agents, agents_dst, ignore=shutil.ignore_patterns("__pycache__"))

    # Add 1 custom user-authored skill
    custom = agents_dst / "skills" / "deploy-custom"
    custom.mkdir(parents=True, exist_ok=True)
    (custom / "SKILL.md").write_text(
        "---\nname: deploy-custom\ndescription: Custom internal deployment runbook\n---\n\n"
        "# Custom Deploy\nDeploy service safely.\n",
        encoding="utf-8",
    )

    # Add 1 malformed skill (must be preserved on disk with warning)
    broken = agents_dst / "skills" / "broken-skill"
    broken.mkdir(parents=True, exist_ok=True)
    (broken / "SKILL.md").write_text(
        "---\nname: [unterminated\n# Broken frontmatter\n",
        encoding="utf-8",
    )
    return repo


class MockLiteRTServer:
    """Local HTTP server mimicking `litert-lm serve` `/v1/embeddings`."""

    def __init__(self) -> None:
        self.mode: str = "ok"
        self.calls: int = 0
        self._server: HTTPServer | None = None
        self._thread: threading.Thread | None = None

    @staticmethod
    def _embed(text: str) -> list[float]:
        low = text.lower()
        # Deterministic 4-dim semantic cluster vectors
        if any(w in low for w in ("deploy", "rollout", "release", "cicd", "shipping")):
            return [1.0, 0.0, 0.0, 0.0]
        if any(w in low for w in ("contrast", "wcag", "accessibility", "aria", "screen reader")):
            return [0.0, 1.0, 0.0, 0.0]
        if any(w in low for w in ("database", "schema", "sql", "migration", "sqlite")):
            return [0.0, 0.0, 1.0, 0.0]
        return [0.0, 0.0, 0.0, 1.0]

    @property
    def url(self) -> str:
        assert self._server is not None
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def start(self) -> None:
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                parent.calls += 1
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                if parent.mode == "http_500":
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(b'{"error":"boom"}')
                    return
                body = json.loads(raw.decode("utf-8"))
                vec = parent._embed(str(body.get("input", "")))
                payload = json.dumps({"data": [{"embedding": vec}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

        self._server = HTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


@pytest.fixture
def mock_litert_server() -> Any:
    srv = MockLiteRTServer()
    srv.start()
    try:
        yield srv
    finally:
        srv.stop()
