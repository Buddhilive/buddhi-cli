"""JSON-RPC 2.0 handlers for Paper2Code workflows and scheduled automations."""

from __future__ import annotations

from typing import Any

from buddhi.app_server.protocol import INVALID_PARAMS, RpcError
from buddhi.core.container import AppContainer
from buddhi.core.scheduler_service import compute_next_run_iso


def register_automation_handlers(container: AppContainer) -> None:
    d = container.dispatcher

    # --- Workflows (Paper2Code) ---

    async def workflow_run(params: dict[str, Any]) -> dict[str, Any]:
        proj = container.repos.upsert_project(str(container.workspace))
        run = await container.workflows.start_paper2code(
            title=str(params.get("title", "Paper2Code Run")),
            input_spec=dict(params.get("input_spec", {})),
            project_id=proj.id,
            thread_id=params.get("thread_id"),
            dry_run=bool(params.get("dry_run", False)),
        )
        return {"workflow": run.model_dump()}

    async def workflow_list(params: dict[str, Any]) -> dict[str, Any]:
        runs = container.repos.list_workflow_runs(limit=int(params.get("limit", 50)))
        return {"workflows": [r.model_dump() for r in runs]}

    async def workflow_get(params: dict[str, Any]) -> dict[str, Any]:
        wid = str(params["workflow_id"])
        for run in container.repos.list_workflow_runs(limit=200):
            if run.id == wid:
                return {"workflow": run.model_dump()}
        raise RpcError(INVALID_PARAMS, f"Workflow not found: {wid}")

    async def workflow_cancel(params: dict[str, Any]) -> dict[str, Any]:
        wid = str(params["workflow_id"])
        updated = container.repos.update_workflow_run(wid, status="cancelled")
        if updated is None:
            raise RpcError(INVALID_PARAMS, f"Workflow not found: {wid}")
        await container.event_bus.emit(
            "workflow.updated",
            {"workflow_id": wid, "status": "cancelled"},
            thread_id=updated.thread_id,
            project_id=updated.project_id,
        )
        return {"workflow": updated.model_dump()}

    # --- Automations & Schedules ---

    async def automation_list(params: dict[str, Any]) -> dict[str, Any]:
        items = container.repos.list_automations()
        return {"automations": [a.model_dump() for a in items]}

    async def automation_create(params: dict[str, Any]) -> dict[str, Any]:
        proj = container.repos.upsert_project(str(container.workspace))
        schedule_kind = str(params.get("schedule_kind", "cron"))
        schedule_expr = str(params["schedule_expr"])
        next_run = compute_next_run_iso(schedule_kind, schedule_expr)
        auto = container.repos.create_automation(
            project_id=proj.id,
            name=str(params["name"]),
            schedule_kind=schedule_kind,
            schedule_expr=schedule_expr,
            target_kind=str(params.get("target_kind", "prompt")),
            target_payload=dict(params.get("target_payload", {})),
            next_run_at=next_run,
        )
        await container.event_bus.emit(
            "automation.updated",
            {"automation_id": auto.id, "action": "created"},
            project_id=proj.id,
        )
        return {"automation": auto.model_dump()}

    async def automation_toggle(params: dict[str, Any]) -> dict[str, Any]:
        aid = str(params["automation_id"])
        enabled = bool(params["enabled"])
        auto = container.repos.toggle_automation(aid, enabled)
        if auto is None:
            raise RpcError(INVALID_PARAMS, f"Automation not found: {aid}")
        await container.event_bus.emit(
            "automation.updated",
            {"automation_id": aid, "enabled": enabled},
            project_id=auto.project_id,
        )
        return {"automation": auto.model_dump()}

    async def automation_delete(params: dict[str, Any]) -> dict[str, Any]:
        aid = str(params["automation_id"])
        deleted = container.repos.delete_automation(aid)
        return {"deleted": deleted}

    async def automation_run(params: dict[str, Any]) -> dict[str, Any]:
        aid = str(params["automation_id"])
        target = next((a for a in container.repos.list_automations() if a.id == aid), None)
        if target is None:
            raise RpcError(INVALID_PARAMS, f"Automation not found: {aid}")
        run_id = await container.scheduler.run_automation(target, trigger_kind="manual")
        return {"run_id": run_id}

    async def automation_runs(params: dict[str, Any]) -> dict[str, Any]:
        runs = container.repos.list_automation_runs(
            automation_id=params.get("automation_id"),
            limit=int(params.get("limit", 50)),
        )
        return {"runs": runs}

    for name, fn in [
        ("workflow/run", workflow_run),
        ("workflow/list", workflow_list),
        ("workflow/get", workflow_get),
        ("workflow/cancel", workflow_cancel),
        ("automation/list", automation_list),
        ("automation/create", automation_create),
        ("automation/toggle", automation_toggle),
        ("automation/delete", automation_delete),
        ("automation/run", automation_run),
        ("automation/runs", automation_runs),
        ("schedule/list", automation_list),
        ("schedule/create", automation_create),
    ]:
        d.register(name, fn)
