"""Stdio JSON-RPC 2.0 transport with 1 MiB frame cap and async notifications."""

from __future__ import annotations

import asyncio
import json
import sys

from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.protocol import (
    PARSE_ERROR,
    RpcErrorBody,
    RpcNotification,
    RpcRequest,
    RpcResponse,
)

MAX_FRAME_BYTES = 1024 * 1024


async def serve_stdio(
    dispatcher: RpcDispatcher,
    *,
    notification_queue: asyncio.Queue[RpcNotification] | None = None,
) -> None:
    loop = asyncio.get_running_loop()
    write_lock = asyncio.Lock()

    async def write_frame(payload: dict[str, object]) -> None:
        async with write_lock:
            sys.stdout.write(json.dumps(payload) + "\n")
            sys.stdout.flush()

    async def pump_notifications() -> None:
        if notification_queue is None:
            return
        while True:
            notif = await notification_queue.get()
            await write_frame(notif.to_wire())

    pump_task: asyncio.Task[None] | None = None
    if notification_queue is not None:
        pump_task = asyncio.create_task(pump_notifications())

    dispatch_tasks: set[asyncio.Task[None]] = set()

    async def _handle_rpc(req: RpcRequest) -> None:
        resp = await dispatcher.dispatch(req)
        # Per JSON-RPC 2.0 / MCP spec, do not emit responses for notifications (id is None)
        if req.id is None:
            return
        await write_frame(resp.to_wire())

    try:
        while True:
            line = await loop.run_in_executor(None, sys.stdin.readline)
            if not line:
                break
            if len(line.encode("utf-8")) > MAX_FRAME_BYTES:
                resp = RpcResponse(
                    id=None,
                    error=RpcErrorBody(code=PARSE_ERROR, message="Frame exceeds 1 MiB cap"),
                )
                await write_frame(resp.to_wire())
                continue
            try:
                req = RpcRequest.model_validate_json(line)
            except Exception as exc:
                resp = RpcResponse(
                    id=None,
                    error=RpcErrorBody(code=PARSE_ERROR, message=str(exc)),
                )
                await write_frame(resp.to_wire())
                continue
            task = asyncio.create_task(_handle_rpc(req))
            dispatch_tasks.add(task)
            task.add_done_callback(dispatch_tasks.discard)
    finally:
        for task in list(dispatch_tasks):
            task.cancel()
        if dispatch_tasks:
            await asyncio.gather(*dispatch_tasks, return_exceptions=True)
        if pump_task is not None:
            pump_task.cancel()
            try:
                await pump_task
            except asyncio.CancelledError:
                pass
