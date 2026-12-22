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
from buddhi.config import load_config, read_daemon_state, write_default_config
from buddhi.core.container import AppContainer
from buddhi.core.headless import EXIT_ERROR, EXIT_INTERRUPTED, EXIT_OK, run_headless_exec
from buddhi.runtime.litert_manager import LiteRTManager, LiteRTNotFoundError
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
mcp_app = typer.Typer(help="Inspect local stdio MCP servers.")

app.add_typer(model_app, name="model")
app.add_typer(hooks_app, name="hooks")
app.add_typer(service_app, name="service")
app.add_typer(workflow_app, name="workflow")
app.add_typer(automation_app, name="automation")
app.add_typer(schedule_app, name="schedule")
app.add_typer(skill_app, name="skill")
app.add_typer(mcp_app, name="mcp")
register_automation_cli(app, workflow_app, automation_app, schedule_app)


def _launch_tui() -> None:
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
    assets = discover_agents_assets(Path.cwd())
    report = {
        "version": __version__,
        "buddhi_home": str(cfg.home_dir),
        "daemon_url": f"http://{cfg.daemon_host}:{cfg.daemon_port}",
        "litert_ok": litert_ok,
        "litert_binary": litert_bin,
        "litert_healthy": mgr.is_healthy(timeout_s=0.5),
        "default_model": f"{cfg.default_model_repo}/{cfg.default_model_file}",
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
    uvicorn.run(fastapi_app, host=cfg.daemon_host, port=cfg.daemon_port, log_level="info")


@app.command("web")
def web_cmd(no_open: bool = typer.Option(False, help="Do not launch browser")) -> None:
    """Open the Angular 22 + angular.lk WebUI over loopback HTTP."""
    cfg = load_config()
    state = read_daemon_state(cfg.daemon_state_path)
    base_url = f"http://{cfg.daemon_host}:{cfg.daemon_port}"
    try:
        health = httpx.get(f"{base_url}/health", timeout=1.0)
        if health.status_code != 200:
            raise httpx.HTTPError("unhealthy")
    except httpx.HTTPError as exc:
        typer.echo(f"Daemon not running on {base_url}. Start it with: buddhi serve", err=True)
        raise typer.Exit(code=EXIT_ERROR) from exc
    if state is None or not state.get("local_token"):
        typer.echo("Missing daemon state token.", err=True)
        raise typer.Exit(code=EXIT_ERROR)
    target_url = base_url
    try:
        resp = httpx.post(
            f"{base_url}/auth/ticket",
            headers={"Authorization": f"Bearer {state['local_token']}"},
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
    res = mgr.run_cli("import", f"--from-huggingface-repo={repo}", filename, timeout_s=600.0)
    typer.echo(res.stdout or res.stderr)
    raise typer.Exit(code=res.returncode)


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


@service_app.command("install")
def service_install_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    cfg = load_config()
    mgr = get_service_manager(cfg)
    path = mgr.install()
    typer.echo(f"Installed user service manifest at {path}")


@service_app.command("status")
def service_status_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    typer.echo(json.dumps(get_service_manager(load_config()).status(), indent=2))


@service_app.command("uninstall")
def service_uninstall_cmd() -> None:
    from buddhi.service.installers import get_service_manager

    removed = get_service_manager(load_config()).uninstall()
    typer.echo(json.dumps({"uninstalled": removed}, indent=2))


def main() -> None:
    try:
        app()
    except KeyboardInterrupt:
        sys.exit(EXIT_INTERRUPTED)
