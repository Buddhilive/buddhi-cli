"""Delegated ``/goal`` task MCP handler (daemon-first + in-process fallback)."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from buddhi.core.errors import CoreError, SqliteVecNotInstalledError
from buddhi.daemon.protocol import DEFAULT_DAEMON_HOST, DEFAULT_DAEMON_PORT


def _resolve_daemon_endpoint(workspace: Path) -> tuple[str, int]:
    desc_path = workspace / ".buddhi" / "daemon.json"
    if desc_path.is_file():
        try:
            raw = json.loads(desc_path.read_text(encoding="utf-8"))
            host = str(raw.get("host", DEFAULT_DAEMON_HOST))
            port = int(raw.get("port", DEFAULT_DAEMON_PORT))
            if host in ("127.0.0.1", "localhost"):
                return host, port
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return DEFAULT_DAEMON_HOST, DEFAULT_DAEMON_PORT


def _submit_via_daemon_http(
    host: str,
    port: int,
    *,
    goal: str,
    verify_cmd: str,
    target_files: list[str],
    max_attempts: int,
    parent_source: str,
    timeout: float = 180.0,
) -> dict[str, Any] | None:
    """POST ``task.submit`` (``wait=True``) to local daemon bypassing proxies."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "task.submit",
            "params": {
                "goal": goal,
                "verify_cmd": verify_cmd,
                "target_files": target_files,
                "max_attempts": max_attempts,
                "parent_source": parent_source,
                "wait": True,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://{host}:{port}/rpc",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            if isinstance(payload, dict) and "result" in payload:
                result = payload["result"]
                if isinstance(result, dict):
                    return result
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None
    return None


def delegate_task_dict(
    goal: str,
    verify_cmd: str,
    target_files: list[str],
    *,
    max_attempts: int = 3,
    parent_source: str = "antigravity_mcp",
    root_path: Path | None = None,
    adapter: Any | None = None,
    force_in_process: bool = False,
) -> dict[str, Any]:
    """Run delegation via running local daemon, or fall back to in-process ``GoalRunner``."""
    ws_root = (root_path or Path.cwd()).resolve()

    if not force_in_process and adapter is None:
        host, port = _resolve_daemon_endpoint(ws_root)
        remote = _submit_via_daemon_http(
            host,
            port,
            goal=goal,
            verify_cmd=verify_cmd,
            target_files=target_files,
            max_attempts=max_attempts,
            parent_source=parent_source,
        )
        if remote is not None:
            return remote

    from buddhi.core.db import CoreDatabase
    from buddhi.core.embeddings import HashTFIDFEmbeddingProvider
    from buddhi.core.memory_engine import MemoryEngine
    from buddhi.core.tool_attention import LazySchemaLoader, ToolVectorStore
    from buddhi.daemon.goal_loop import GoalRunner
    from buddhi.daemon.litert_adapter import LiteRTLMAdapter

    active_adapter = adapter if adapter is not None else LiteRTLMAdapter()
    with CoreDatabase(ws_root, embedding_dim=768) as db:
        provider = HashTFIDFEmbeddingProvider(dimension=768)
        mem = MemoryEngine(db, provider)
        vector_store = ToolVectorStore(db, provider)
        schema_loader = LazySchemaLoader(db)
        runner = GoalRunner(
            db=db,
            workspace=ws_root,
            adapter=active_adapter,
            memory_engine=mem,
            vector_store=vector_store,
            schema_loader=schema_loader,
        )
        result = asyncio.run(
            runner.run(
                goal=goal,
                verify_cmd=verify_cmd,
                target_files=target_files,
                parent_source=parent_source,
                max_attempts=max_attempts,
            )
        )
        return result.to_dict()


def execute_delegate_task(
    goal: str,
    verify_cmd: str,
    target_files: list[str],
    *,
    max_attempts: int = 3,
    root_path: Path | None = None,
    adapter: Any | None = None,
    force_in_process: bool = False,
) -> str:
    """MCP JSON wrapper for ``buddhi_delegate_task``."""
    try:
        result = delegate_task_dict(
            goal=goal,
            verify_cmd=verify_cmd,
            target_files=target_files,
            max_attempts=max_attempts,
            parent_source="antigravity_mcp",
            root_path=root_path,
            adapter=adapter,
            force_in_process=force_in_process,
        )
        return json.dumps(result, ensure_ascii=False)
    except SqliteVecNotInstalledError as exc:
        return json.dumps({"status": "failed", "error": str(exc)})
    except ImportError as exc:
        return json.dumps(
            {
                "status": "failed",
                "error": f"Core/daemon dependencies unavailable: {exc}. "
                'Install with: uv pip install "buddhi-ai[core]"',
            }
        )
    except (CoreError, ValueError, RuntimeError) as exc:
        return json.dumps({"status": "failed", "error": str(exc)})
