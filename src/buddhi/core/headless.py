"""Headless `buddhi exec` runner, NDJSON emitter, and canonical exit codes."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from buddhi.config import load_config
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


async def run_headless_exec(
    prompt: str,
    *,
    workspace: Path,
    model: str | None = None,
    as_json: bool = False,
    json_result: bool = False,
    detach: bool = False,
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
                print(result_obj["finalText"])
            else:
                print(f"Error: {result_obj.get('error', 'execution failed')}", file=sys.stderr)
        return exit_code
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    finally:
        await container.drain_and_shutdown()
