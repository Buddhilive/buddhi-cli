"""CLI command for ``buddhi tui`` (optional ``[tui]`` extra)."""

from __future__ import annotations

import typer

from buddhi.daemon.protocol import DEFAULT_DAEMON_HOST, DEFAULT_DAEMON_PORT

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})


def _load_tui_app() -> type:
    """Import ``BuddhiTUIApp`` lazily so core CLI installs remain lightweight."""
    import textual  # type: ignore[import-not-found] # noqa: F401
    import websockets  # type: ignore[import-not-found] # noqa: F401

    from buddhi.tui.app import BuddhiTUIApp

    return BuddhiTUIApp


def tui_cmd(
    host: str = typer.Option(
        DEFAULT_DAEMON_HOST,
        "--host",
        help="Loopback daemon host (127.0.0.1 or localhost).",
    ),
    port: int = typer.Option(
        DEFAULT_DAEMON_PORT,
        "--port",
        help="Daemon WebSocket port.",
    ),
) -> None:
    """Launch the BuddhiAI Terminal UI connected to the local daemon."""
    if host not in _LOOPBACK_HOSTS:
        typer.echo(
            f"Error: TUI connects strictly to loopback hosts (127.0.0.1/localhost), got {host!r}.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        app_cls = _load_tui_app()
    except ImportError:
        typer.echo(
            "Error: TUI dependencies are not installed. Run: uv sync --extra tui",
            err=True,
        )
        raise typer.Exit(code=1) from None

    app_cls(host=host, port=port).run()
