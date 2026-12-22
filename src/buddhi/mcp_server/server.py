"""MCP stdio server bridge (`buddhi-mcp`)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from buddhi.app_server.handlers.core import register_core_handlers
from buddhi.app_server.stdio import serve_stdio
from buddhi.config import load_config
from buddhi.core.container import AppContainer


def main() -> None:
    cfg = load_config()
    container = AppContainer(cfg, workspace=Path.cwd(), non_tty=True)
    container.start_sync()
    register_core_handlers(container)
    try:
        asyncio.run(serve_stdio(container.dispatcher))
    finally:
        container.db.close()
