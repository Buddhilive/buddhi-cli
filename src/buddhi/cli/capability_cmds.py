"""CLI commands for managing and inspecting the Unified Capability Graph (`buddhi capability`)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Annotated

import typer

from buddhi.capabilities.models import (
    CapabilityKind,
    CapabilityScope,
    DbCapabilityInput,
    GatePolicy,
    RetrievalQuery,
)
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.config import load_config
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories


def _build_service() -> tuple[DatabaseManager, CapabilityGraphService]:
    cfg = load_config()
    cfg.ensure_dirs()
    db = DatabaseManager(cfg.db_path, backups_dir=cfg.backups_dir, artifacts_dir=cfg.artifacts_dir)
    db.initialize()
    repos = Repositories(db)
    svc = CapabilityGraphService(db, Path.cwd(), repos=repos)
    return db, svc


def register_capability_cli(capability_app: typer.Typer) -> None:
    """Attach `buddhi capability *` subcommands to the root CLI Typer group."""

    @capability_app.command("list")
    def capability_list_cmd(
        kind: str = typer.Option("", "--kind", help="Filter by capability kind"),
        include_unavailable: bool = typer.Option(
            True, "--all/--active-only", help="Include disabled/unavailable nodes"
        ),
    ) -> None:
        db, svc = _build_service()
        try:
            nodes, conflicts = svc.list_capabilities(include_unavailable=include_unavailable)
            if kind:
                nodes = [n for n in nodes if n.kind == kind]
            typer.echo(
                json.dumps(
                    {
                        "count": len(nodes),
                        "nodes": [
                            {
                                "id": n.id,
                                "kind": n.kind,
                                "name": n.name,
                                "scope": n.scope,
                                "source": n.source,
                                "version": n.version,
                                "enabled": n.enabled,
                                "status": n.status,
                                "summary": n.summary_tier1,
                            }
                            for n in nodes
                        ],
                        "conflicts": conflicts,
                    },
                    indent=2,
                )
            )
        finally:
            db.close()

    @capability_app.command("add")
    def capability_add_cmd(
        kind: str = typer.Argument(..., help="tool|skill|rule|workflow|agent_preset"),
        name: str = typer.Argument(..., help="Capability name"),
        summary: str = typer.Option(..., "--summary", help="Tier-1 compressed summary"),
        payload: str = typer.Option("", "--payload", help="Tier-2 inline markdown/text payload"),
        payload_file: Annotated[
            Path | None, typer.Option("--file", help="Read Tier-2 payload from file")
        ] = None,
        scope: str = typer.Option("workspace", "--scope", help="workspace|global"),
        phase: str = typer.Option("", "--phase", help="Comma-separated required phases"),
        mandatory: bool = typer.Option(False, "--mandatory", help="Mark rule as mandatory"),
    ) -> None:
        body = payload_file.read_text(encoding="utf-8") if payload_file else payload
        policy = GatePolicy(
            required_phases=[p.strip() for p in phase.split(",") if p.strip()],
            mandatory=mandatory,
        )
        spec = DbCapabilityInput(
            kind=kind,  # type: ignore[arg-type]
            name=name,
            scope=scope,  # type: ignore[arg-type]
            summary_tier1=summary,
            payload_tier2=body,
            gate_policy=policy,
        )
        db, svc = _build_service()
        try:
            saved = svc.upsert_db_capability(spec)
            typer.echo(json.dumps(saved.model_dump(), indent=2))
        finally:
            db.close()

    @capability_app.command("update")
    def capability_update_cmd(
        kind: str = typer.Argument(..., help="tool|skill|rule|workflow|agent_preset"),
        name: str = typer.Argument(..., help="Capability name"),
        summary: str = typer.Option(..., "--summary", help="Updated Tier-1 summary"),
        payload: str = typer.Option("", "--payload", help="Updated Tier-2 payload"),
        payload_file: Annotated[
            Path | None, typer.Option("--file", help="Read updated Tier-2 payload from file")
        ] = None,
        scope: str = typer.Option("workspace", "--scope", help="workspace|global"),
    ) -> None:
        from buddhi.capabilities.ingestion import make_node_id

        body = payload_file.read_text(encoding="utf-8") if payload_file else payload
        db, svc = _build_service()
        try:
            ws_root = svc.workspace_root if scope == "workspace" else ""
            existing_id = make_node_id(
                kind,  # type: ignore[arg-type]
                name,
                scope,  # type: ignore[arg-type]
                "database",
                ws_root,
            )
            existing = svc.repo.get_node(existing_id)
            gate_policy = existing.gate_policy if existing is not None else GatePolicy()
            input_schema = existing.input_schema if existing is not None else {}
            metadata = existing.metadata if existing is not None else {}
            attachments = (
                list(metadata.get("attachments", []))
                if isinstance(metadata.get("attachments"), list)
                else []
            )
            enabled = existing.enabled if existing is not None else True
            spec = DbCapabilityInput(
                kind=kind,  # type: ignore[arg-type]
                name=name,
                scope=scope,  # type: ignore[arg-type]
                summary_tier1=summary,
                payload_tier2=body,
                input_schema=input_schema,
                gate_policy=gate_policy,
                metadata=metadata,
                attachments=attachments,
                enabled=enabled,
            )
            saved = svc.upsert_db_capability(spec)
            typer.echo(json.dumps(saved.model_dump(), indent=2))
        finally:
            db.close()

    @capability_app.command("disable")
    def capability_disable_cmd(
        capability_id: str = typer.Argument(..., help="Capability node ID"),
    ) -> None:
        db, svc = _build_service()
        try:
            updated = svc.set_enabled(capability_id, False)
            if updated is None:
                typer.echo(json.dumps({"error": f"Unknown capability ID: {capability_id}"}))
                raise typer.Exit(code=1)
            typer.echo(
                json.dumps(
                    {
                        "id": updated.id,
                        "enabled": updated.enabled,
                        "status": updated.status,
                    },
                    indent=2,
                )
            )
        finally:
            db.close()

    @capability_app.command("sync")
    def capability_sync_cmd(
        introspect_mcp: bool = typer.Option(
            True, "--mcp/--no-mcp", help="Introspect trusted local stdio MCP servers"
        ),
    ) -> None:
        db, svc = _build_service()
        try:
            report = asyncio.run(svc.sync_workspace(introspect_mcp=introspect_mcp))
            typer.echo(json.dumps(report.model_dump(), indent=2))
        finally:
            db.close()

    @capability_app.command("inspect")
    def capability_inspect_cmd(
        capability_id: str = typer.Argument(..., help="Capability node ID"),
    ) -> None:
        db, svc = _build_service()
        try:
            node = svc.repo.get_node(capability_id)
            if node is None:
                typer.echo(json.dumps({"error": f"Unknown capability ID: {capability_id}"}))
                raise typer.Exit(code=1)
            edges = svc.repo.get_neighbors([capability_id], direction="both")
            typer.echo(
                json.dumps(
                    {
                        "node": node.model_dump(),
                        "edges": [e.model_dump() for e in edges],
                    },
                    indent=2,
                )
            )
        finally:
            db.close()

    @capability_app.command("explain-retrieval")
    def capability_explain_cmd(
        intent: str = typer.Argument(..., help="Task intent query"),
        session_id: str = typer.Option("", "--session", help="Optional session ID"),
        top_k: int = typer.Option(12, "--top-k"),
        budget: int = typer.Option(1500, "--budget"),
    ) -> None:
        db, svc = _build_service()
        try:
            report = svc.explain_retrieval(
                RetrievalQuery(
                    intent=intent,
                    session_id=session_id or None,
                    top_k=top_k,
                    token_budget=budget,
                )
            )
            typer.echo(json.dumps(report.model_dump(), indent=2))
        finally:
            db.close()


def _type_refs(_k: CapabilityKind, _s: CapabilityScope) -> None:
    """Keep typing imports explicit."""
