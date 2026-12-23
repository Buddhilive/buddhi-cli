"""AppContainer wiring core services, lifecycle startup, drain, and graceful shutdown."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from buddhi.agents_loader.hooks import HookTrustGate
from buddhi.agents_loader.watcher import AgentsWatcher
from buddhi.app_server.auth import AuthManager
from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.ws_hub import WebSocketHub
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.config import BuddhiConfig
from buddhi.core.agent_runner import AgentRunner
from buddhi.core.approvals import ApprovalService
from buddhi.core.event_bus import EventBus
from buddhi.core.goal_engine import GoalEngine
from buddhi.core.scheduler_service import SchedulerService
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.core.workflow_service import WorkflowService
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.runtime.litert_manager import LiteRTManager, LiteRTNotFoundError, LiteRTStartupError
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories

logger = logging.getLogger(__name__)


class AppContainer:
    """Owns all daemon-scoped services with deterministic startup and teardown."""

    def __init__(
        self,
        config: BuddhiConfig,
        workspace: Path | None = None,
        *,
        non_tty: bool = False,
    ) -> None:
        self.config = config
        self.workspace = (workspace or Path.cwd()).resolve()
        self.db = DatabaseManager(
            config.db_path,
            backups_dir=config.backups_dir,
            artifacts_dir=config.artifacts_dir,
        )
        self.repos = Repositories(self.db)
        self.event_bus = EventBus(self.repos)
        self.auth = AuthManager(config.daemon_port)
        self.ws_hub = WebSocketHub(
            max_clients=config.ws_max_clients,
            outbox_max_frames=config.ws_outbox_max_frames,
            outbox_max_bytes=config.ws_outbox_max_bytes,
            heartbeat_interval_s=config.ws_heartbeat_interval_s,
        )
        self.dispatcher = RpcDispatcher(
            normal_pool_size=config.normal_pool_size,
            slow_pool_size=config.slow_pool_size,
        )
        self.litert_manager = LiteRTManager(config)
        self.litert_client = LiteRTClient(self.litert_manager.base_url)
        self.hook_gate = HookTrustGate(self.repos)
        self.approvals = ApprovalService(self.repos, self.event_bus, non_tty=non_tty)
        self.mcp_bridge = McpToolBridge(self.workspace)
        self.capabilities = CapabilityGraphService(
            self.db,
            self.workspace,
            mcp_bridge=self.mcp_bridge,
            repos=self.repos,
            approvals=self.approvals,
            hook_gate=self.hook_gate,
        )
        self.runner = AgentRunner(
            config=config,
            repos=self.repos,
            event_bus=self.event_bus,
            approvals=self.approvals,
            litert_client=self.litert_client,
            hook_gate=self.hook_gate,
            mcp_bridge=self.mcp_bridge,
            capabilities=self.capabilities,
            ensure_runtime=self.ensure_litert_started,
            resolve_model=self.litert_manager.resolve_default_model_id,
        )
        self.watcher = AgentsWatcher(
            self.workspace,
            self._on_agents_changed,
            on_paths_changed=self._on_agents_paths_changed,
        )
        self.workflows = WorkflowService(
            self.repos,
            self.event_bus,
            agent_runner=self.runner,
            workspace=self.workspace,
        )
        self.scheduler = SchedulerService(
            self.repos,
            self.event_bus,
            on_trigger=self._on_automation_trigger,
        )
        self.event_bus.register_broadcaster(self.ws_hub.broadcast)
        self.shutting_down = False
        self.request_shutdown: Callable[[], None] | None = None
        self._litert_start_lock = asyncio.Lock()

    async def ensure_litert_started(self, *, startup_timeout_s: float = 30.0) -> dict[str, Any]:
        """Ensure local LiteRT-LM serve is healthy; emit server.warning on GPU fallback."""
        async with self._litert_start_lock:
            if await asyncio.to_thread(self.litert_manager.is_healthy, 0.5):
                return {"status": "ready", "mode": "attached"}
            try:
                info = await asyncio.to_thread(
                    self.litert_manager.start, startup_timeout_s=startup_timeout_s
                )
            except (LiteRTNotFoundError, LiteRTStartupError) as exc:
                await self.event_bus.emit(
                    "server.warning",
                    {"code": "LITERT_UNAVAILABLE", "message": str(exc)},
                )
                return {"status": "unavailable", "error": str(exc)}
            for warn in info.get("warnings") or []:
                warn_text = str(warn)
                code = (
                    "LITERT_GPU_FALLBACK"
                    if "LITERT_GPU_FALLBACK" in warn_text
                    else "LITERT_WARNING"
                )
                await self.event_bus.emit(
                    "server.warning",
                    {"code": code, "message": warn_text},
                )
            return info

    async def _on_automation_trigger(self, auto: Any) -> dict[str, Any]:
        if auto.target_kind == "workflow":
            run = await self.workflows.start_paper2code(
                title=auto.name,
                input_spec=auto.target_payload,
                project_id=auto.project_id,
                dry_run=bool(auto.target_payload.get("dry_run", False)),
            )
            return {
                "status": "passed" if run.status == "completed" else "failed",
                "workflow_run_id": run.id,
                "summary": f"Workflow {run.id} finished with {run.status}",
            }
        if auto.target_kind == "prompt":
            prompt = str(auto.target_payload.get("prompt") or auto.name)
            thread = self.repos.create_thread(
                project_id=auto.project_id,
                title=f"Automation: {auto.name[:60]}",
                source="automation",
            )
            outcome = await self.runner.run_turn(
                thread_id=thread.id,
                prompt=prompt,
                workspace=self.workspace,
            )
            return {
                "status": "passed" if outcome.get("status") == "passed" else "failed",
                "thread_id": thread.id,
                "summary": str(outcome.get("final_text") or outcome.get("error") or ""),
            }
        if auto.target_kind == "goal":
            objective = str(auto.target_payload.get("objective") or auto.name)
            verify_cmds = [str(c) for c in (auto.target_payload.get("verify_cmds") or [])]
            thread = self.repos.create_thread(
                project_id=auto.project_id,
                title=f"Goal Automation: {auto.name[:60]}",
                source="automation",
            )
            engine = GoalEngine(self.repos)
            goal = engine.create_goal(thread.id, objective, verify_cmds=verify_cmds)
            outcome = await self.runner.run_turn(
                thread_id=thread.id,
                prompt=objective,
                workspace=self.workspace,
                goal_id=goal.id,
            )
            if verify_cmds and outcome.get("status") == "passed":
                verified = await engine.run_verification_pipeline(
                    goal.id,
                    workspace=self.workspace,
                    turn_id=str(outcome.get("turn_id") or "") or None,
                )
                return {
                    "status": "passed" if verified.state == "passed" else "failed",
                    "thread_id": thread.id,
                    "summary": verified.escalation_reason or f"Goal state: {verified.state}",
                }
            return {
                "status": "passed" if outcome.get("status") == "passed" else "failed",
                "thread_id": thread.id,
                "summary": str(outcome.get("final_text") or outcome.get("error") or ""),
            }
        return {"status": "passed", "summary": f"Scheduled job '{auto.name}' triggered"}

    async def _on_agents_paths_changed(self, paths: set[Path]) -> None:
        try:
            await self.capabilities.sync_workspace(paths=paths, introspect_mcp=True)
        except Exception as exc:
            logger.warning("Incremental capability sync failed: %s", exc)

    async def _on_agents_changed(self, event_method: str) -> None:
        await self.event_bus.emit(
            event_method,
            {"workspace": str(self.workspace)},
        )

    def start_sync(self) -> None:
        self.config.ensure_dirs()
        self.db.initialize()
        self.repos.upsert_project(str(self.workspace))

    async def start_async(self) -> None:
        if self.config.capability_subgraph_mode:
            try:
                await self.capabilities.sync_workspace(introspect_mcp=True)
            except Exception as exc:
                logger.warning("Initial capability sync failed: %s", exc)
        self.watcher.start()
        self.scheduler.start()

    async def drain_and_shutdown(self) -> dict[str, Any]:
        self.dispatcher.set_draining(True)
        self.shutting_down = True
        await self.scheduler.stop()
        await self.watcher.stop()
        await self.litert_client.aclose()
        self.litert_manager.stop()
        self.db.close()
        return {"status": "stopped"}
