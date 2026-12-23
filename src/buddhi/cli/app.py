"""Root Typer CLI application for `buddhi`."""

from __future__ import annotations

import asyncio
import json
import sys
import webbrowser
from pathlib import Path

import httpx
import typer
import uvicorn

from buddhi import __version__
from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.hooks import HookTrustGate, compute_hook_bundle_digest
from buddhi.app_server.server import create_app
from buddhi.cli.automation_cmds import register_automation_cli
from buddhi.cli.capability_cmds import register_capability_cli
from buddhi.config import load_config, read_daemon_state, write_default_config
from buddhi.core.container import AppContainer
from buddhi.core.headless import EXIT_ERROR, EXIT_INTERRUPTED, EXIT_OK, run_headless_exec
from buddhi.runtime import litert_models
from buddhi.runtime.litert_manager import LiteRTManager, LiteRTNotFoundError
from buddhi.service.lifecycle import DaemonStartupError, ensure_daemon
from buddhi.storage.db import DatabaseManager
from buddhi.storage.repositories import Repositories

app = typer.Typer(
    name="buddhi",
    help="Buddhi local-only agentic coding platform powered by LiteRT-LM CLI.",
    no_args_is_help=False,
)
model_app = typer.Typer(help="Manage local LiteRT-LM models.")
hooks_app = typer.Typer(help="Inspect and trust workspace .agents/hooks.json.")
service_app = typer.Typer(help="Install or manage user-scoped OS background service.")
workflow_app = typer.Typer(help="Run Paper2Code multi-stage workflows.")
automation_app = typer.Typer(help="Manage scheduled automations.")
schedule_app = typer.Typer(help="Manage recurring task schedules.")
skill_app = typer.Typer(help="Inspect discovered .agents/ skills.")
mcp_app = typer.Typer(help="Inspect and serve local stdio MCP servers.")
capability_app = typer.Typer(help="Manage and inspect the Unified Capability Graph.")
approval_app = typer.Typer(help="List and respond to pending tool approvals.")
plugin_app = typer.Typer(help="Inspect and toggle discovered .agents/ plugins.")
session_app = typer.Typer(help="List, inspect, or delete local conversation sessions.")

app.add_typer(model_app, name="model")
app.add_typer(hooks_app, name="hooks")
app.add_typer(service_app, name="service")
app.add_typer(workflow_app, name="workflow")
app.add_typer(automation_app, name="automation")
app.add_typer(schedule_app, name="schedule")
app.add_typer(skill_app, name="skill")
app.add_typer(mcp_app, name="mcp")
app.add_typer(capability_app, name="capability")
app.add_typer(approval_app, name="approval")
app.add_typer(plugin_app, name="plugin")
app.add_typer(session_app, name="session")
register_automation_cli(app, workflow_app, automation_app, schedule_app)
register_capability_cli(capability_app)


def _launch_tui() -> None:
    cfg = load_config()
    try:
        ensure_daemon(cfg, timeout_s=20.0)
    except DaemonStartupError as exc:
        typer.echo(f"Warning: {exc}", err=True)
    from buddhi.tui.app import BuddhiTuiApp

    BuddhiTuiApp().run()


@app.callback(invoke_without_command=True)
def default_callback(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        _launch_tui()


@app.command("tui")
def tui_cmd() -> None:
    """Launch the Textual interactive TUI."""
    _launch_tui()


@app.command("chat")
def chat_cmd() -> None:
    """Alias for `buddhi tui`."""
    _launch_tui()


@app.command("init")
def init_cmd() -> None:
    """Initialize ~/.buddhi configuration and runtime directories."""
    cfg = load_config()
    path = write_default_config(cfg)
    typer.echo(f"Initialized Buddhi config at {path}")


@app.command("doctor")
def doctor_cmd() -> None:
    """Check local LiteRT-LM CLI availability, daemon health, and .agents/ discovery."""
    cfg = load_config()
    mgr = LiteRTManager(cfg)
    try:
        litert_bin = mgr.resolve_binary()
        litert_ok = True
    except LiteRTNotFoundError as exc:
        litert_bin = str(exc)
        litert_ok = False
    installed_ids: list[str] = []
    resolved_model: str | None = None
    model_error: str | None = None
    if litert_ok:
        try:
            installed = mgr.list_installed_models()
            installed_ids = [item.id for item in installed]
            resolved_model = litert_models.resolve_model_id(cfg.resolved_model_id, installed)
        except (litert_models.ModelResolutionError, RuntimeError) as exc:
            model_error = str(exc)
    assets = discover_agents_assets(Path.cwd())
    report = {
        "version": __version__,
        "buddhi_home": str(cfg.home_dir),
        "daemon_url": f"http://{cfg.daemon_host}:{cfg.daemon_port}",
        "litert_ok": litert_ok,
        "litert_binary": litert_bin,
        "litert_healthy": mgr.is_healthy(timeout_s=0.5),
        "default_model": f"{cfg.default_model_repo}/{cfg.default_model_file}",
        "configured_model_id": cfg.resolved_model_id,
        "resolved_model_id": resolved_model,
        "installed_models": installed_ids,
        "model_error": model_error,
        "agents_skills": len(assets.skills),
        "agents_rules": len(assets.rules),
        "agents_mcp": len(assets.mcp_servers),
        "agents_warnings": assets.warnings,
    }
    typer.echo(json.dumps(report, indent=2))
    if not litert_ok:
        raise typer.Exit(code=EXIT_ERROR)


@app.command("serve")
def serve_cmd(
    host: str = typer.Option(None, help="Loopback bind host (default 127.0.0.1)"),
    port: int = typer.Option(None, help="Loopback bind port (default 7420)"),
) -> None:
    """Start the local Buddhi JSON-RPC 2.0 daemon."""
    cfg = load_config()
    if host is not None:
        cfg = cfg.model_copy(update={"daemon_host": host})
    if port is not None:
        cfg = cfg.model_copy(update={"daemon_port": port})
    container = AppContainer(cfg, workspace=Path.cwd())
    fastapi_app = create_app(container)
    server = uvicorn.Server(
        uvicorn.Config(fastapi_app, host=cfg.daemon_host, port=cfg.daemon_port, log_level="info")
    )

    def _trigger_shutdown() -> None:
        server.should_exit = True

    container.request_shutdown = _trigger_shutdown
    server.run()


@app.command("web")
def web_cmd(no_open: bool = typer.Option(False, help="Do not launch browser")) -> None:
    """Open the Angular 22 + angular.lk WebUI over loopback HTTP."""
    cfg = load_config()
    try:
        handle = ensure_daemon(cfg, timeout_s=20.0)
    except DaemonStartupError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=EXIT_ERROR) from exc
    base_url = handle.base_url
    token = handle.token
    if not token:
        state = read_daemon_state(cfg.daemon_state_path)
        token = str(state["local_token"]) if state and state.get("local_token") else None
    if not token:
        typer.echo("Missing daemon state token.", err=True)
        raise typer.Exit(code=EXIT_ERROR)
    target_url = base_url
    try:
        resp = httpx.post(
            f"{base_url}/auth/ticket",
            headers={"Authorization": f"Bearer {token}"},
            timeout=2.0,
        )
        if resp.status_code == 200:
            ticket = resp.json().get("ticket")
            if ticket:
                target_url = f"{base_url}/#ticket={ticket}"
    except httpx.HTTPError:
        pass
    typer.echo(f"Open WebUI at {target_url}")
    if not no_open:
        webbrowser.open(target_url)


@app.command("desktop")
def desktop_cmd() -> None:
    """Launch the built-from-source Tauri v2 Desktop app."""
    import os
    import subprocess

    cfg = load_config()
    try:
        ensure_daemon(cfg, timeout_s=20.0)
    except DaemonStartupError as exc:
        typer.echo(f"Warning: {exc}", err=True)

    candidates = [
        Path(os.environ["BUDDHI_DESKTOP_BIN"]) if os.environ.get("BUDDHI_DESKTOP_BIN") else None,
        Path.cwd()
        / "desktop"
        / "src-tauri"
        / "target"
        / "release"
        / ("buddhi-desktop.exe" if os.name == "nt" else "buddhi-desktop"),
    ]
    for cand in candidates:
        if cand and cand.exists():
            subprocess.Popen([str(cand)])
            return
    typer.echo(
        "Desktop binary not built yet. Build from source with: pnpm --dir desktop tauri build",
        err=True,
    )
    raise typer.Exit(code=EXIT_ERROR)


@app.command("exec")
def exec_cmd(
    prompt: str = typer.Argument(..., help="Task prompt for the local agent"),
    model: str = typer.Option(None, help="Local model ID override"),
    as_json: bool = typer.Option(False, "--json", help="Emit NDJSON events to stdout"),
    json_result: bool = typer.Option(False, "--json-result", help="Emit final JSON result object"),
    detach: bool = typer.Option(False, "--detach", help="Return detached job descriptor"),
    transcript: str = typer.Option(
        "normal",
        "--transcript",
        help="Human transcript verbosity: summary|normal|verbose",
    ),
) -> None:
    """Execute a headless coding task against the local LiteRT-LM runtime."""
    code = asyncio.run(
        run_headless_exec(
            prompt,
            workspace=Path.cwd(),
            model=model,
            as_json=as_json,
            json_result=json_result,
            detach=detach,
            transcript=transcript,
        )
    )
    raise typer.Exit(code=code)


@app.command("exit-codes")
def exit_codes_cmd() -> None:
    """Print canonical CLI exit codes."""
    typer.echo(
        json.dumps({"ok": EXIT_OK, "error": EXIT_ERROR, "interrupted": EXIT_INTERRUPTED}, indent=2)
    )


@app.command("schema")
def schema_cmd() -> None:
    """Export canonical JSON-RPC request/response schema."""
    from buddhi.app_server.protocol import RpcNotification, RpcRequest, RpcResponse

    typer.echo(
        json.dumps(
            {
                "RpcRequest": RpcRequest.model_json_schema(),
                "RpcResponse": RpcResponse.model_json_schema(),
                "RpcNotification": RpcNotification.model_json_schema(),
            },
            indent=2,
        )
    )


@model_app.command("list")
def model_list_cmd() -> None:
    mgr = LiteRTManager(load_config())
    typer.echo(json.dumps(mgr.list_models(), indent=2))


@model_app.command("status")
def model_status_cmd() -> None:
    cfg = load_config()
    mgr = LiteRTManager(cfg)
    typer.echo(
        json.dumps(
            {
                "base_url": mgr.base_url,
                "healthy": mgr.is_healthy(timeout_s=0.5),
                "backend": mgr.active_backend,
                "default_model": f"{cfg.default_model_repo}/{cfg.default_model_file}",
            },
            indent=2,
        )
    )


@model_app.command("pull")
def model_pull_cmd(
    repo: str = typer.Argument(..., help="Hugging Face LiteRT repo ID"),
    filename: str = typer.Argument(..., help=".litertlm filename"),
) -> None:
    mgr = LiteRTManager(load_config())
    res = litert_models.import_model(mgr.run_cli, filename, repo=repo, timeout_s=600.0)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


@model_app.command("import")
def model_import_cmd(
    target: str = typer.Argument(..., help="Local .litertlm path or filename"),
    repo: str | None = typer.Option(None, "--repo", help="Optional Hugging Face repo ID"),
) -> None:
    mgr = LiteRTManager(load_config())
    res = litert_models.import_model(mgr.run_cli, target, repo=repo, timeout_s=600.0)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


@model_app.command("describe")
def model_describe_cmd(name: str = typer.Argument(..., help="Model ID")) -> None:
    mgr = LiteRTManager(load_config())
    res = litert_models.describe_model(mgr.run_cli, name)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


@model_app.command("rename")
def model_rename_cmd(
    old_name: str = typer.Argument(..., help="Current model ID"),
    new_name: str = typer.Argument(..., help="New model ID"),
) -> None:
    mgr = LiteRTManager(load_config())
    res = litert_models.rename_model(mgr.run_cli, old_name, new_name)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


@model_app.command("delete")
def model_delete_cmd(name: str = typer.Argument(..., help="Model ID")) -> None:
    mgr = LiteRTManager(load_config())
    res = litert_models.delete_model(mgr.run_cli, name)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


@model_app.command("use")
def model_use_cmd(model_id: str = typer.Argument(..., help="Installed LiteRT-LM model ID")) -> None:
    cfg = load_config()
    cfg.ensure_dirs()
    mgr = LiteRTManager(cfg)
    resolved = model_id
    try:
        installed = mgr.list_installed_models()
        if installed:
            resolved = litert_models.resolve_model_id(model_id, installed)
    except (LiteRTNotFoundError, RuntimeError):
        pass
    updated = cfg.model_copy(update={"default_model_id": resolved})
    if cfg.config_path.exists():
        text = cfg.config_path.read_text(encoding="utf-8")
        found = False
        lines: list[str] = []
        for line in text.splitlines():
            if line.strip().startswith("default_model_id"):
                lines.append(f'default_model_id = "{resolved}"')
                found = True
            else:
                lines.append(line)
        if not found:
            lines.append(f'default_model_id = "{resolved}"')
        cfg.config_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        write_default_config(updated)
    typer.echo(json.dumps({"default_model_id": resolved}, indent=2))


@hooks_app.command("status")
def hooks_status_cmd() -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        gate = HookTrustGate(Repositories(db))
        digest = compute_hook_bundle_digest(Path.cwd())
        typer.echo(
            json.dumps(
                {
                    "has_hooks": digest is not None,
                    "bundle_sha256": digest,
                    "trusted": gate.is_trusted(Path.cwd()),
                },
                indent=2,
            )
        )
    finally:
        db.close()


@hooks_app.command("trust")
def hooks_trust_cmd() -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        gate = HookTrustGate(Repositories(db))
        digest = gate.approve(Path.cwd())
        typer.echo(json.dumps({"trusted": True, "bundle_sha256": digest}, indent=2))
    finally:
        db.close()


@skill_app.command("list")
def skill_list_cmd() -> None:
    assets = discover_agents_assets(Path.cwd())
    typer.echo(
        json.dumps(
            [
                {"name": s.name, "description": s.description, "scope": s.scope}
                for s in assets.skills
            ],
            indent=2,
        )
    )


@mcp_app.command("list")
def mcp_list_cmd() -> None:
    assets = discover_agents_assets(Path.cwd())
    typer.echo(
        json.dumps(
            [
                {"name": s.name, "command": s.command, "args": s.args, "scope": s.scope}
                for s in assets.mcp_servers.values()
            ],
            indent=2,
        )
    )


@mcp_app.command("trust")
def mcp_trust_cmd() -> None:
    """Approve workspace `.agents/mcp_config.json` SHA-256 digest for local introspection."""
    from buddhi.capabilities.ingestion import McpTrustGate

    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        gate = McpTrustGate(Repositories(db))
        digest = gate.approve(Path.cwd())
        typer.echo(json.dumps({"trusted": True, "mcp_config_sha256": digest}, indent=2))
    finally:
        db.close()


@mcp_app.command("install")
def mcp_install_cmd(
    antigravity: bool = typer.Option(
        True, "--antigravity", help="Write project `.agents/mcp_config.json` entry"
    ),
    workspace: str | None = typer.Option(
        None, "--workspace", help="Project workspace path (default cwd)"
    ),
) -> None:
    """Register a project-isolated stdio MCP proxy for Antigravity."""
    from buddhi.mcp_server.proxy import install_antigravity_mcp_config

    if not antigravity:
        typer.echo("Only --antigravity is currently supported.", err=True)
        raise typer.Exit(code=EXIT_ERROR)
    target_ws = (Path(workspace) if workspace else Path.cwd()).expanduser().resolve()
    path = install_antigravity_mcp_config(target_ws)
    typer.echo(json.dumps({"installed": str(path), "workspace": str(target_ws)}, indent=2))


@mcp_app.command("serve")
def mcp_serve_cmd(
    mode: str = typer.Option("capability", "--mode", help="capability | legacy"),
    transport: str = typer.Option("stdio", "--transport", help="stdio | http"),
    workspace: str | None = typer.Option(
        None, "--workspace", help="Project workspace path (default cwd)"
    ),
    proxy: bool = typer.Option(
        False,
        "--proxy",
        help="Proxy stdio MCP through the shared loopback daemon (auto-starts daemon)",
    ),
    host: str = typer.Option("127.0.0.1", "--host", help="Loopback bind host (http only)"),
    port: int = typer.Option(7421, "--port", help="Loopback bind port (http only)"),
    promote_tools: bool = typer.Option(
        False, "--promote-tools", help="Emit notifications/tools/list_changed on hydration"
    ),
) -> None:
    """Start the local-only Unified Capability Graph MCP server."""
    from buddhi.config import validate_loopback_host
    from buddhi.mcp_server.http_transport import create_mcp_http_app
    from buddhi.mcp_server.proxy import run_mcp_proxy_stdio
    from buddhi.mcp_server.server import run_mcp_stdio

    target_ws = (Path(workspace) if workspace else Path.cwd()).expanduser().resolve()
    cfg = load_config()
    if proxy:
        if transport != "stdio":
            typer.echo("--proxy requires --transport stdio.", err=True)
            raise typer.Exit(code=EXIT_ERROR)
        asyncio.run(run_mcp_proxy_stdio(cfg, workspace=target_ws))
        return

    if mode not in {"capability", "legacy"}:
        typer.echo(f"Invalid --mode {mode!r}; expected capability or legacy.", err=True)
        raise typer.Exit(code=EXIT_ERROR)
    if transport not in {"stdio", "http"}:
        typer.echo(f"Invalid --transport {transport!r}; expected stdio or http.", err=True)
        raise typer.Exit(code=EXIT_ERROR)

    container = AppContainer(cfg, workspace=target_ws, non_tty=True)
    container.start_sync()

    if transport == "stdio":
        try:
            asyncio.run(
                run_mcp_stdio(container, mode=mode, promote_tools=promote_tools)
            )
        finally:
            container.db.close()
        return

    try:
        safe_host = validate_loopback_host(host)
    except ValueError as exc:
        typer.echo(f"Invalid loopback host {host!r}: {exc}", err=True)
        raise typer.Exit(code=EXIT_ERROR) from exc
    asyncio.run(container.capabilities.sync_workspace(introspect_mcp=True))
    http_app, auth = create_mcp_http_app(
        container,
        host=safe_host,
        port=port,
        mode=mode,
        promote_tools=promote_tools,
    )
    typer.echo(
        json.dumps(
            {"url": f"http://{safe_host}:{port}/mcp", "bearer_token": auth.local_token},
            indent=2,
        ),
        err=True,
    )
    if mode == "capability":
        container.watcher.start()
    try:
        uvicorn.run(http_app, host=safe_host, port=port, log_level="warning")
    finally:
        if mode == "capability":
            asyncio.run(container.watcher.stop())
        container.db.close()


@service_app.command("install")
def service_install_cmd(
    manifest_only: bool = typer.Option(
        False, "--manifest-only", help="Write service manifest without registering with OS"
    ),
) -> None:
    from buddhi.service.installers import get_service_manager

    cfg = load_config()
    mgr = get_service_manager(cfg)
    path = mgr.install(register=not manifest_only)
    typer.echo(f"Installed user service manifest at {path}")


@service_app.command("start")
def service_start_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    typer.echo(json.dumps(get_service_manager(load_config()).start(), indent=2))


@service_app.command("stop")
def service_stop_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    typer.echo(json.dumps(get_service_manager(load_config()).stop(), indent=2))


@service_app.command("status")
def service_status_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    typer.echo(json.dumps(get_service_manager(load_config()).status(), indent=2))


@service_app.command("uninstall")
def service_uninstall_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    removed = get_service_manager(load_config()).uninstall()
    typer.echo(json.dumps({"uninstalled": removed}, indent=2))


@approval_app.command("list")
def approval_list_cmd(
    pending_only: bool = typer.Option(False, "--pending", help="Show pending approvals only"),
) -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        items = Repositories(db).list_approvals(pending_only=pending_only)
        typer.echo(json.dumps([a.model_dump() for a in items], indent=2))
    finally:
        db.close()


@approval_app.command("respond")
def approval_respond_cmd(
    approval_id: str = typer.Argument(..., help="Approval ID"),
    decision: str = typer.Argument(..., help="approved_once | approved_session | denied"),
    reason: str = typer.Option("", "--reason", help="Optional decision note"),
) -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        if decision not in {"approved_once", "approved_session", "denied"}:
            typer.echo(f"Invalid decision: {decision}", err=True)
            raise typer.Exit(code=EXIT_ERROR)
        rec = Repositories(db).resolve_approval(
            approval_id, status=decision, decided_by="cli", reason=reason or None
        )
        if rec is None:
            typer.echo(f"Approval not found: {approval_id}", err=True)
            raise typer.Exit(code=EXIT_ERROR)
        typer.echo(json.dumps(rec.model_dump(), indent=2))
    finally:
        db.close()


@plugin_app.command("list")
def plugin_list_cmd() -> None:
    assets = discover_agents_assets(Path.cwd())
    plugins = [
        {"name": a.name, "scope": a.scope, "path": str(a.path), "kind": "agent"}
        for a in assets.agents
    ]
    typer.echo(json.dumps({"plugins": plugins}, indent=2))


@session_app.command("list")
def session_list_cmd(limit: int = typer.Option(20, "--limit")) -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        threads = Repositories(db).list_threads(limit=limit)
        typer.echo(json.dumps([t.model_dump() for t in threads], indent=2))
    finally:
        db.close()


@session_app.command("show")
def session_show_cmd(thread_id: str = typer.Argument(..., help="Thread/session ID")) -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        repos = Repositories(db)
        thread = repos.get_thread(thread_id)
        if thread is None:
            typer.echo(f"Session not found: {thread_id}", err=True)
            raise typer.Exit(code=EXIT_ERROR)
        items = repos.list_turn_items(thread_id)
        typer.echo(
            json.dumps(
                {"thread": thread.model_dump(), "items": [i.model_dump() for i in items]},
                indent=2,
            )
        )
    finally:
        db.close()


@session_app.command("delete")
def session_delete_cmd(thread_id: str = typer.Argument(..., help="Thread/session ID")) -> None:
    cfg = load_config()
    db = DatabaseManager(cfg.db_path)
    db.initialize()
    try:
        deleted = Repositories(db).delete_thread(thread_id)
        typer.echo(json.dumps({"thread_id": thread_id, "deleted": deleted}, indent=2))
    finally:
        db.close()


def main() -> None:
    try:
        app()
    except KeyboardInterrupt:
        sys.exit(EXIT_INTERRUPTED)
