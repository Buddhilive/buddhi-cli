"""Headless `buddhi exec` runner, NDJSON emitter, and canonical exit codes."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from buddhi.config import load_config, read_daemon_state
from buddhi.core.container import AppContainer

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INTERRUPTED = 130


def build_result_payload(
    *,
    status: str,
    stop_reason: str,
    final_text: str,
    session_id: str,
    turn_id: str,
    model: str,
    workspace: str,
    exit_code: int,
    error: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "type": "result",
        "status": status,
        "stopReason": stop_reason,
        "finalText": final_text,
        "sessionId": session_id,
        "turnId": turn_id,
        "model": model,
        "effort": "default",
        "workspace": workspace,
        "exitCode": exit_code,
    }
    if error:
        payload["error"] = error
    return payload


def _try_submit_detached_to_daemon(
    *,
    host: str,
    port: int,
    token: str,
    thread_id: str,
    prompt: str,
    workspace: Path,
    model: str,
) -> bool:
    """Check if daemon is healthy and trigger a background turn via loopback HTTP."""
    base = f"http://{host}:{port}"
    try:
        health = httpx.get(f"{base}/health", timeout=0.5)
        if health.status_code != 200:
            return False
    except httpx.HTTPError:
        return False

    # Spawn a lightweight detached helper that awaits the daemon RPC without blocking caller
    cmd = [
        sys.executable,
        "-m",
        "buddhi.core.headless",
        "--worker",
        "--thread-id",
        thread_id,
        "--workspace",
        str(workspace.resolve()),
        "--model",
        model,
        "--daemon-url",
        base,
        "--daemon-token",
        token,
        prompt,
    ]
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)
    return True


def _spawn_detached_local_worker(
    *,
    thread_id: str,
    prompt: str,
    workspace: Path,
    model: str,
) -> None:
    cmd = [
        sys.executable,
        "-m",
        "buddhi.core.headless",
        "--worker",
        "--thread-id",
        thread_id,
        "--workspace",
        str(workspace.resolve()),
        "--model",
        model,
        prompt,
    ]
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)


async def run_headless_exec(
    prompt: str,
    *,
    workspace: Path,
    model: str | None = None,
    as_json: bool = False,
    json_result: bool = False,
    detach: bool = False,
    transcript: str = "normal",
    spawn_detached_worker: bool = True,
) -> int:
    cfg = load_config()
    container = AppContainer(cfg, workspace=workspace, non_tty=True)
    container.start_sync()
    try:
        proj = container.repos.upsert_project(str(workspace.resolve()))
        thread = container.repos.create_thread(project_id=proj.id, title=prompt[:80], source="cli")
        chosen_model = model or cfg.default_model_file.removesuffix(".litertlm")

        if detach:
            turn = container.repos.create_turn(thread.id, prompt, model_id=chosen_model)
            if spawn_detached_worker:
                state = read_daemon_state(cfg.daemon_state_path)
                submitted = False
                if state and state.get("local_token"):
                    submitted = _try_submit_detached_to_daemon(
                        host=str(state.get("host") or cfg.daemon_host),
                        port=int(state.get("port") or cfg.daemon_port),
                        token=str(state["local_token"]),
                        thread_id=thread.id,
                        prompt=prompt,
                        workspace=workspace,
                        model=chosen_model,
                    )
                if not submitted:
                    _spawn_detached_local_worker(
                        thread_id=thread.id,
                        prompt=prompt,
                        workspace=workspace,
                        model=chosen_model,
                    )
            print(
                json.dumps(
                    {
                        "threadId": thread.id,
                        "turnId": turn.id,
                        "status": "running",
                        "detached": True,
                    }
                )
            )
            return EXIT_OK

        if as_json:
            async def _ndjson_broadcaster(method: str, params: dict[str, Any]) -> None:
                print(json.dumps({"method": method, "params": params}), flush=True)

            container.event_bus.register_broadcaster(_ndjson_broadcaster)
        elif transcript == "verbose":
            async def _verbose_broadcaster(method: str, params: dict[str, Any]) -> None:
                if method in {"task.stream", "server.warning", "terminal.exit"}:
                    print(f"[{method}] {json.dumps(params)}", file=sys.stderr, flush=True)

            container.event_bus.register_broadcaster(_verbose_broadcaster)

        outcome = await container.runner.run_turn(
            thread_id=thread.id,
            prompt=prompt,
            workspace=workspace,
            model=chosen_model,
        )
        ok = outcome.get("status") == "passed"
        exit_code = EXIT_OK if ok else EXIT_ERROR
        result_obj = build_result_payload(
            status="passed" if ok else "error",
            stop_reason="verified" if ok else "error",
            final_text=str(outcome.get("final_text") or ""),
            session_id=thread.id,
            turn_id=str(outcome.get("turn_id") or ""),
            model=chosen_model,
            workspace=str(workspace.resolve()),
            exit_code=exit_code,
            error=outcome.get("error"),
        )
        if as_json or json_result:
            print(json.dumps(result_obj))
        else:
            if ok:
                if transcript == "summary":
                    first_line = (result_obj["finalText"].splitlines() or [""])[0]
                    print(f"[{result_obj['status']}] {first_line}")
                else:
                    print(result_obj["finalText"])
            else:
                print(f"Error: {result_obj.get('error', 'execution failed')}", file=sys.stderr)
        return exit_code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    finally:
        await container.drain_and_shutdown()


async def _run_detached_worker_main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="buddhi.core.headless")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--thread-id", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--daemon-url", default="")
    parser.add_argument("--daemon-token", default="")
    parser.add_argument("prompt")
    ns = parser.parse_args(argv)

    if ns.daemon_url and ns.daemon_token:
        try:
            async with httpx.AsyncClient(timeout=300.0) as client:
                await client.post(
                    f"{ns.daemon_url}/rpc",
                    headers={"Authorization": f"Bearer {ns.daemon_token}"},
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "turn/start",
                        "params": {
                            "thread_id": ns.thread_id,
                            "prompt": ns.prompt,
                            "workspace": ns.workspace,
                            "model": ns.model,
                        },
                    },
                )
            return EXIT_OK
        except httpx.HTTPError:
            pass

    cfg = load_config()
    container = AppContainer(cfg, workspace=Path(ns.workspace), non_tty=True)
    container.start_sync()
    try:
        await container.runner.run_turn(
            thread_id=ns.thread_id,
            prompt=ns.prompt,
            workspace=Path(ns.workspace),
            model=ns.model,
        )
        return EXIT_OK
    finally:
        await container.drain_and_shutdown()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_run_detached_worker_main(sys.argv[1:])))
