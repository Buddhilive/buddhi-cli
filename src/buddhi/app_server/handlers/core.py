"""Registers core JSON-RPC 2.0 handlers onto RpcDispatcher."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from buddhi import __version__
from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.hooks import compute_hook_bundle_digest
from buddhi.app_server.protocol import INVALID_PARAMS, RpcError
from buddhi.core.approvals import args_digest
from buddhi.core.container import AppContainer
from buddhi.core.tools.filesystem import tool_read_file
from buddhi.core.tools.git import tool_git_diff, tool_git_status
from buddhi.core.tools.terminal import run_terminal_command


def register_core_handlers(container: AppContainer) -> None:
    d = container.dispatcher

    async def initialize(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "protocolVersion": "2.0",
            "serverInfo": {"name": "buddhi-daemon", "version": __version__},
            "workspace": str(container.workspace),
            "model": container.config.default_model_file.removesuffix(".litertlm"),
            "localOnly": True,
        }

    async def shutdown(params: dict[str, Any]) -> dict[str, Any]:
        d.set_draining(True)
        if container.request_shutdown is not None:
            loop = asyncio.get_running_loop()
            loop.call_later(0.05, container.request_shutdown)
        return {"status": "draining"}

    async def daemon_health(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "draining" if d.draining else "ok",
            "pid": os.getpid(),
            "version": __version__,
            "litert_healthy": container.litert_manager.is_healthy(timeout_s=0.5),
            "ws_clients": container.ws_hub.client_count,
        }

    async def system_info(params: dict[str, Any]) -> dict[str, Any]:
        litert_bin: str | None = None
        try:
            litert_bin = container.litert_manager.resolve_binary()
        except Exception:
            litert_bin = None
        return {
            "version": __version__,
            "workspace": str(container.workspace),
            "buddhi_home": str(container.config.home_dir),
            "daemon": f"http://{container.config.daemon_host}:{container.config.daemon_port}",
            "litert_binary": litert_bin,
            "litert_healthy": container.litert_manager.is_healthy(timeout_s=0.5),
            "active_backend": container.litert_manager.active_backend,
            "context_budget": container.config.context_budget,
        }

    # Threads & Turns
    async def session_create(params: dict[str, Any]) -> dict[str, Any]:
        proj = container.repos.upsert_project(str(container.workspace))
        thread = container.repos.create_thread(
            project_id=proj.id,
            title=str(params.get("title", "")),
            source=str(params.get("source", "web")),
        )
        return thread.model_dump()

    async def thread_list(params: dict[str, Any]) -> dict[str, Any]:
        threads = container.repos.list_threads(limit=int(params.get("limit", 50)))
        return {"threads": [t.model_dump() for t in threads]}

    async def thread_get(params: dict[str, Any]) -> dict[str, Any]:
        tid = str(params["thread_id"])
        thread = container.repos.get_thread(tid)
        if thread is None:
            raise RpcError(INVALID_PARAMS, f"Thread not found: {tid}")
        turns = container.repos.list_turns(tid)
        items = container.repos.list_turn_items(tid)
        return {
            "thread": thread.model_dump(),
            "turns": [t.model_dump() for t in turns],
            "items": [i.model_dump() for i in items],
        }

    async def thread_delete(params: dict[str, Any]) -> dict[str, Any]:
        return {"deleted": container.repos.delete_thread(str(params["thread_id"]))}

    async def turn_start(params: dict[str, Any]) -> dict[str, Any]:
        thread_id = str(params["thread_id"])
        prompt = str(params["prompt"])
        ws = Path(str(params.get("workspace", container.workspace)))
        model = params.get("model")
        return await container.runner.run_turn(
            thread_id=thread_id,
            prompt=prompt,
            workspace=ws,
            model=str(model) if model else None,
        )

    async def turn_interrupt(params: dict[str, Any]) -> dict[str, Any]:
        turn_id = str(params["turn_id"])
        interrupted = container.runner.interrupt_turn(turn_id)
        return {"turn_id": turn_id, "interrupted": interrupted}

    async def event_replay(params: dict[str, Any]) -> dict[str, Any]:
        return container.repos.replay_events(
            after_seq=int(params.get("after_seq", 0)),
            limit=int(params.get("limit", 500)),
            thread_id=params.get("thread_id"),
        )

    # Approvals
    async def approval_list(params: dict[str, Any]) -> dict[str, Any]:
        pending_only = bool(params.get("pending_only", False))
        items = container.repos.list_approvals(pending_only=pending_only)
        return {
            "approvals": [{**a.model_dump(), "args_hash": args_digest(a.args)} for a in items]
        }

    async def approval_respond(params: dict[str, Any]) -> dict[str, Any]:
        return await container.approvals.respond(
            str(params["approval_id"]),
            str(params["decision"]),
            reason=params.get("reason"),
            turn_id=params.get("turn_id"),
            call_id=params.get("call_id"),
            args_hash=params.get("args_hash"),
        )

    # Models (LiteRT-LM)
    async def model_list(params: dict[str, Any]) -> dict[str, Any]:
        return {"models": container.litert_manager.list_models()}

    async def model_status(params: dict[str, Any]) -> dict[str, Any]:
        return {
            "healthy": container.litert_manager.is_healthy(timeout_s=0.5),
            "base_url": container.litert_manager.base_url,
            "backend": container.litert_manager.active_backend,
            "default_model": container.config.default_model_file,
        }

    async def model_restart(params: dict[str, Any]) -> dict[str, Any]:
        container.litert_manager.stop()
        return container.litert_manager.start(startup_timeout_s=30.0)

    async def model_pull(params: dict[str, Any]) -> dict[str, Any]:
        repo = str(params["repo"])
        filename = str(params["filename"])
        res = await asyncio.to_thread(
            container.litert_manager.run_cli,
            "import",
            f"--from-huggingface-repo={repo}",
            filename,
            timeout_s=600.0,
        )
        return {"returncode": res.returncode, "stdout": res.stdout, "stderr": res.stderr}

    async def model_describe(params: dict[str, Any]) -> dict[str, Any]:
        name = str(params["name"])
        res = await asyncio.to_thread(container.litert_manager.run_cli, "describe", name)
        return {"returncode": res.returncode, "stdout": res.stdout, "stderr": res.stderr}

    async def model_delete(params: dict[str, Any]) -> dict[str, Any]:
        name = str(params["name"])
        res = await asyncio.to_thread(container.litert_manager.run_cli, "delete", name)
        return {"returncode": res.returncode, "stdout": res.stdout, "stderr": res.stderr}

    async def model_use(params: dict[str, Any]) -> dict[str, Any]:
        model_file = str(params["model"])
        container.config = container.config.model_copy(update={"default_model_file": model_file})
        await container.event_bus.emit(
            "settings.changed", {"area": "model", "default_model_file": model_file}
        )
        return {"default_model": model_file}

    # .agents/ extensions
    async def skill_list(params: dict[str, Any]) -> dict[str, Any]:
        assets = discover_agents_assets(container.workspace)
        return {
            "skills": [
                {
                    "name": s.name,
                    "description": s.description,
                    "scope": s.scope,
                    "path": str(s.path),
                }
                for s in assets.skills
            ],
            "warnings": assets.warnings,
        }

    async def rule_list(params: dict[str, Any]) -> dict[str, Any]:
        assets = discover_agents_assets(container.workspace)
        return {
            "rules": [{"name": r.name, "scope": r.scope, "path": str(r.path)} for r in assets.rules]
        }

    async def hook_list(params: dict[str, Any]) -> dict[str, Any]:
        digest = compute_hook_bundle_digest(container.workspace)
        trusted = container.hook_gate.is_trusted(container.workspace)
        return {
            "has_hooks": digest is not None,
            "bundle_sha256": digest,
            "trusted": trusted,
        }

    async def hook_trust(params: dict[str, Any]) -> dict[str, Any]:
        digest = container.hook_gate.approve(container.workspace)
        await container.event_bus.emit("settings.changed", {"area": "hooks", "trusted": True})
        return {"trusted": True, "bundle_sha256": digest}

    async def mcp_list(params: dict[str, Any]) -> dict[str, Any]:
        assets = discover_agents_assets(container.workspace)
        return {
            "servers": [
                {"name": s.name, "command": s.command, "args": s.args, "scope": s.scope}
                for s in assets.mcp_servers.values()
            ]
        }

    async def settings_get(params: dict[str, Any]) -> dict[str, Any]:
        return container.config.model_dump()

    async def settings_update(params: dict[str, Any]) -> dict[str, Any]:
        allowed_keys = {
            "theme",
            "litert_backend",
            "litert_speculative_decoding",
            "default_model_file",
            "default_model_repo",
            "context_budget",
        }
        updates = {k: v for k, v in params.items() if k in allowed_keys}
        if updates:
            container.config = container.config.model_copy(update=updates)
            await container.event_bus.emit(
                "settings.changed", {"area": "config", "updates": updates}
            )
        return container.config.model_dump()

    # Workspace tools
    async def file_read(params: dict[str, Any]) -> dict[str, Any]:
        return tool_read_file(container.workspace, str(params["path"]))

    async def git_status(params: dict[str, Any]) -> dict[str, Any]:
        return tool_git_status(container.workspace)

    async def git_diff(params: dict[str, Any]) -> dict[str, Any]:
        return tool_git_diff(container.workspace, params.get("path"))

    async def terminal_exec(params: dict[str, Any]) -> dict[str, Any]:
        cmd = str(params["command"])
        raw_tid = params.get("thread_id")
        thread_id = str(raw_tid) if raw_tid else ""
        if not thread_id or container.repos.get_thread(thread_id) is None:
            proj = container.repos.upsert_project(str(container.workspace))
            thread_id = container.repos.create_thread(
                project_id=proj.id, title="Terminal command", source="web"
            ).id
        allowed, reason = await container.approvals.request_approval(
            thread_id=thread_id,
            turn_id=params.get("turn_id"),
            call_id=params.get("call_id"),
            tool_name="terminal_exec",
            args={"command": cmd},
            workspace=container.workspace,
        )
        if not allowed:
            raise RpcError(INVALID_PARAMS, f"Terminal command denied: {reason}")
        return await run_terminal_command(cmd, container.workspace)

    for name, fn in [
        ("initialize", initialize),
        ("shutdown", shutdown),
        ("daemon.health", daemon_health),
        ("system.info", system_info),
        ("session.create", session_create),
        ("thread/create", session_create),
        ("thread/list", thread_list),
        ("thread/get", thread_get),
        ("thread/delete", thread_delete),
        ("turn/start", turn_start),
        ("turn/interrupt", turn_interrupt),
        ("task.submit", turn_start),
        ("event/replay", event_replay),
        ("approval/list", approval_list),
        ("approval/respond", approval_respond),
        ("model/list", model_list),
        ("model/status", model_status),
        ("model/restart", model_restart),
        ("model/pull", model_pull),
        ("model/describe", model_describe),
        ("model/delete", model_delete),
        ("model/use", model_use),
        ("skill/list", skill_list),
        ("rule/list", rule_list),
        ("hook/list", hook_list),
        ("hook/trust", hook_trust),
        ("mcp/list", mcp_list),
        ("settings/get", settings_get),
        ("settings/update", settings_update),
        ("file/read", file_read),
        ("git/status", git_status),
        ("file/diff", git_diff),
        ("terminal/exec", terminal_exec),
    ]:
        d.register(name, fn)
