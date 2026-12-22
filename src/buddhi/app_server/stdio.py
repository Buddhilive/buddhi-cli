"""Stdio JSON-RPC 2.0 transport with 1 MiB frame cap."""

from __future__ import annotations

import asyncio
import json
import sys

from buddhi.app_server.dispatcher import RpcDispatcher
from buddhi.app_server.protocol import PARSE_ERROR, RpcErrorBody, RpcRequest, RpcResponse

MAX_FRAME_BYTES = 1024 * 1024


async def serve_stdio(dispatcher: RpcDispatcher) -> None:
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            break
        if len(line.encode("utf-8")) > MAX_FRAME_BYTES:
            resp = RpcResponse(
                id=None,
                error=RpcErrorBody(code=PARSE_ERROR, message="Frame exceeds 1 MiB cap"),
            )
            sys.stdout.write(json.dumps(resp.to_wire()) + "\n")
            sys.stdout.flush()
            continue
        try:
            req = RpcRequest.model_validate_json(line)
        except Exception as exc:
            resp = RpcResponse(id=None, error=RpcErrorBody(code=PARSE_ERROR, message=str(exc)))
            sys.stdout.write(json.dumps(resp.to_wire()) + "\n")
            sys.stdout.flush()
            continue
        resp = await dispatcher.dispatch(req)
        sys.stdout.write(json.dumps(resp.to_wire()) + "\n")
        sys.stdout.flush()
