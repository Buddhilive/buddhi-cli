"""Core agent turn execution loop with `.agents/` context and 70% budget compaction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.hooks import HookTrustGate
from buddhi.config import BuddhiConfig
from buddhi.core.approvals import ApprovalService
from buddhi.core.event_bus import EventBus
from buddhi.core.tools.registry import TOOL_SCHEMAS, execute_tool
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.runtime.tokenizer import estimate_messages_tokens, is_context_pressure
from buddhi.storage.repositories import Repositories

MAX_TOOL_ROUNDS = 8


class AgentRunner:
    """Runs streaming coding-agent turns against the local LiteRT-LM runtime."""

    def __init__(
        self,
        *,
        config: BuddhiConfig,
        repos: Repositories,
        event_bus: EventBus,
        approvals: ApprovalService,
        litert_client: LiteRTClient,
        hook_gate: HookTrustGate,
    ) -> None:
        self.config = config
        self.repos = repos
        self.event_bus = event_bus
        self.approvals = approvals
        self.litert_client = litert_client
        self.hook_gate = hook_gate

    def build_system_prompt(self, workspace: Path) -> str:
        assets = discover_agents_assets(workspace)
        parts = [
            "You are Buddhi, a local-only AI coding agent running via LiteRT-LM CLI.",
            f"Workspace: {workspace.resolve()}",
        ]
        if assets.rules:
            parts.append("## Workspace Rules")
            for rule in assets.rules[:10]:
                parts.append(f"### {rule.name}\n{rule.content[:1500]}")
        if assets.skills:
            parts.append("## Available Skills")
            for skill in assets.skills[:30]:
                parts.append(f"- {skill.name}: {skill.description}")
        return "\n\n".join(parts)

    async def run_turn(
        self,
        *,
        thread_id: str,
        prompt: str,
        workspace: Path,
        model: str | None = None,
        goal_id: str | None = None,
    ) -> dict[str, Any]:
        chosen_model = model or self.config.default_model_file.removesuffix(".litertlm")
        turn = self.repos.create_turn(thread_id, prompt, model_id=chosen_model, goal_id=goal_id)
        self.repos.append_turn_item(turn.id, thread_id, "user_message", prompt)

        await self.event_bus.emit(
            "task.stream",
            {
                "task_id": turn.id,
                "phase": "context",
                "token_usage": 0,
                "log_line": "Loading workspace context",
            },
            thread_id=thread_id,
            turn_id=turn.id,
        )

        # Hook trust check (SessionStart)
        self.hook_gate.run_event(
            workspace, "SessionStart", {"thread_id": thread_id, "turn_id": turn.id}
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.build_system_prompt(workspace)},
            {"role": "user", "content": prompt},
        ]
        total_in = 0
        total_out = 0
        final_text = ""

        try:
            for _ in range(MAX_TOOL_ROUNDS):
                used = estimate_messages_tokens(messages)
                if is_context_pressure(used, self.config.context_budget):
                    await self.event_bus.emit(
                        "server.warning",
                        {
                            "code": "CONTEXT_PRESSURE",
                            "message": (
                                f"Context at {used}/{self.config.context_budget} "
                                "tokens; compacting."
                            ),
                        },
                        thread_id=thread_id,
                        turn_id=turn.id,
                    )
                    # Keep system + most recent 4 messages
                    if len(messages) > 5:
                        messages = [messages[0], *messages[-4:]]

                await self.event_bus.emit(
                    "task.stream",
                    {
                        "task_id": turn.id,
                        "phase": "reason",
                        "token_usage": used,
                        "log_line": f"Calling {chosen_model}",
                    },
                    thread_id=thread_id,
                    turn_id=turn.id,
                )

                delta_buffer: list[str] = []

                result = await self.litert_client.stream_chat(
                    model=chosen_model,
                    messages=messages,
                    tools=TOOL_SCHEMAS,
                    on_delta=delta_buffer.append,
                )
                total_in += result.prompt_tokens
                total_out += result.completion_tokens

                for chunk in delta_buffer:
                    await self.event_bus.emit(
                        "item.delta",
                        {"thread_id": thread_id, "turn_id": turn.id, "delta": chunk},
                        thread_id=thread_id,
                        turn_id=turn.id,
                    )

                if not result.tool_calls:
                    final_text = result.text
                    self.repos.append_turn_item(
                        turn.id,
                        thread_id,
                        "assistant_message",
                        final_text,
                        token_count=result.completion_tokens,
                    )
                    break

                messages.append({"role": "assistant", "content": result.text or ""})
                for tc in result.tool_calls:
                    try:
                        parsed_args = json.loads(tc.arguments) if tc.arguments else {}
                    except json.JSONDecodeError:
                        parsed_args = {}
                    self.repos.append_turn_item(
                        turn.id,
                        thread_id,
                        "tool_call",
                        tc.arguments,
                        tool_name=tc.name,
                        call_id=tc.id,
                    )
                    allowed, reason = await self.approvals.request_approval(
                        thread_id=thread_id,
                        turn_id=turn.id,
                        call_id=tc.id,
                        tool_name=tc.name,
                        args=parsed_args,
                        workspace=workspace,
                    )
                    if not allowed:
                        self.repos.append_turn_item(
                            turn.id,
                            thread_id,
                            "tool_result",
                            reason,
                            tool_name=tc.name,
                            call_id=tc.id,
                            status="denied",
                        )
                        messages.append(
                            {"role": "user", "content": f"Tool {tc.name} denied: {reason}"}
                        )
                        continue

                    await self.event_bus.emit(
                        "task.stream",
                        {
                            "task_id": turn.id,
                            "phase": "tool",
                            "token_usage": total_in + total_out,
                            "log_line": f"Running {tc.name}",
                        },
                        thread_id=thread_id,
                        turn_id=turn.id,
                    )
                    output = await execute_tool(tc.name, parsed_args, workspace)
                    output_text = json.dumps(output)
                    self.repos.append_turn_item(
                        turn.id,
                        thread_id,
                        "tool_result",
                        output_text,
                        tool_name=tc.name,
                        call_id=tc.id,
                    )
                    messages.append(
                        {"role": "user", "content": f"Tool {tc.name} output: {output_text[:4000]}"}
                    )

            self.repos.complete_turn(
                turn.id,
                status="passed",
                final_text=final_text,
                stop_reason="completed",
                input_tokens=total_in,
                output_tokens=total_out,
            )
            await self.event_bus.emit(
                "thread.updated",
                {"thread_id": thread_id, "turn_id": turn.id, "status": "completed"},
                thread_id=thread_id,
                turn_id=turn.id,
            )
            return {
                "thread_id": thread_id,
                "turn_id": turn.id,
                "status": "passed",
                "final_text": final_text,
                "model": chosen_model,
                "input_tokens": total_in,
                "output_tokens": total_out,
            }
        except Exception as exc:
            self.repos.complete_turn(
                turn.id,
                status="error",
                error_text=str(exc),
                stop_reason="error",
                input_tokens=total_in,
                output_tokens=total_out,
            )
            await self.event_bus.emit(
                "thread.updated",
                {"thread_id": thread_id, "turn_id": turn.id, "status": "error", "error": str(exc)},
                thread_id=thread_id,
                turn_id=turn.id,
            )
            return {
                "thread_id": thread_id,
                "turn_id": turn.id,
                "status": "error",
                "error": str(exc),
                "model": chosen_model,
            }
