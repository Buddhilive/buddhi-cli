"""AppContainer wiring core services, lifecycle startup, drain, and graceful shutdown."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.agents_loader.hooks import HookTrustGate
from buddhi.agents_loader.watcher import AgentsWatcher
from buddhi.app_server.auth import AuthManager
from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.ws_hub import WebSocketHub
from buddhi.config import BuddhiConfig
from buddhi.core.agent_runner import AgentRunner
from buddhi.core.approvals import ApprovalService
from buddhi.core.event_bus import EventBus
from buddhi.core.scheduler_service import SchedulerService
from buddhi.core.workflow_service import WorkflowService
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.runtime.litert_manager import LiteRTManager
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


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
        self.runner = AgentRunner(
            config=config,
            repos=self.repos,
            event_bus=self.event_bus,
            approvals=self.approvals,
            litert_client=self.litert_client,
            hook_gate=self.hook_gate,
        )
        self.watcher = AgentsWatcher(self.workspace, self._on_agents_changed)
        self.workflows = WorkflowService(self.repos, self.event_bus)
        self.scheduler = SchedulerService(
            self.repos,
            self.event_bus,
            on_trigger=self._on_automation_trigger,
        )
        self.event_bus.register_broadcaster(self.ws_hub.broadcast)
        self.shutting_down = False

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
        return {"status": "passed", "summary": f"Scheduled job '{auto.name}' triggered"}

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
