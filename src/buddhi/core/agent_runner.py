"""Core agent turn execution loop with `.agents/` context and 70% budget compaction."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from buddhi.agents_loader.discovery import discover_agents_assets
from buddhi.agents_loader.hooks import HookTrustGate
from buddhi.capabilities.models import RetrievalQuery
from buddhi.capabilities.service import CapabilityGraphService
from buddhi.config import BuddhiConfig
from buddhi.core.approvals import ApprovalService
from buddhi.core.event_bus import EventBus
from buddhi.core.goal_engine import GoalEngine, GoalRuntimeContext
from buddhi.core.tools.mcp_bridge import McpToolBridge
from buddhi.core.tools.registry import TOOL_SCHEMAS, execute_tool
from buddhi.mcp_server.capability_tools import (
    CAPABILITY_META_TOOL_NAMES,
    CAPABILITY_META_TOOLS,
    dispatch_capability_meta_tool,
)
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.runtime.tokenizer import estimate_messages_tokens, is_context_pressure
from buddhi.storage.repositories import Repositories

MAX_TOOL_ROUNDS = 8
MAX_SYSTEM_PROMPT_CHARS = 3200

GOAL_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_goal",
            "description": "Read the active /goal state for the current thread.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_goal",
            "description": "Update the active /goal objective.",
            "parameters": {
                "type": "object",
                "properties": {"objective": {"type": "string"}},
                "required": ["objective"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_goal_checks",
            "description": "Propose a verification shell command for two-step user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["command", "reason"],
            },
        },
    },
]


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
        mcp_bridge: McpToolBridge | None = None,
        capabilities: CapabilityGraphService | None = None,
        ensure_runtime: Callable[[], Awaitable[Any]] | None = None,
        resolve_model: Callable[[], str] | None = None,
    ) -> None:
        self.config = config
        self.repos = repos
        self.event_bus = event_bus
        self.approvals = approvals
        self.litert_client = litert_client
        self.hook_gate = hook_gate
        self.mcp_bridge = mcp_bridge
        self.capabilities = capabilities
        self._ensure_runtime = ensure_runtime
        self._resolve_model = resolve_model
        self._active_turns: dict[str, asyncio.Event] = {}

    def interrupt_turn(self, turn_id: str) -> bool:
        cancel_ev = self._active_turns.get(turn_id)
        if cancel_ev is None:
            return False
        cancel_ev.set()
        return True

    def build_system_prompt(
        self,
        workspace: Path,
        *,
        prompt: str | None = None,
        session_id: str | None = None,
        token_budget: int | None = None,
    ) -> str:
        if (
            self.config.capability_subgraph_mode
            and self.capabilities is not None
            and prompt
        ):
            budget = token_budget or self.config.capability_token_budget
            subgraph = self.capabilities.retrieve(
                RetrievalQuery(
                    intent=prompt,
                    session_id=session_id,
                    workspace=str(workspace.resolve()),
                    token_budget=budget,
                )
            )
            parts = [
                "You are Buddhi, a local-only AI coding agent running via LiteRT-LM CLI.",
                f"Workspace: {workspace.resolve()}",
                "Use capability_retrieve / capability_hydrate / capability_invoke / "
                "capability_state for dynamic tools and skills.",
            ]
            if subgraph.mandatory_rules:
                parts.append("## Mandatory Rules")
                for stub in subgraph.mandatory_rules:
                    parts.append(f"- [{stub.id}] {stub.name}: {stub.summary}")
            if subgraph.nodes:
                parts.append("## Retrieved Capability Subgraph (Tier-1)")
                for stub in subgraph.nodes:
                    parent = f" (parent: {stub.parent_id})" if stub.parent_id else ""
                    parts.append(
                        f"- [{stub.id}] ({stub.kind}) {stub.name}: {stub.summary}{parent}"
                    )
            rendered = "\n\n".join(parts)
            if len(rendered) > MAX_SYSTEM_PROMPT_CHARS:
                rendered = rendered[:MAX_SYSTEM_PROMPT_CHARS] + "\n..."
            return rendered

        assets = discover_agents_assets(workspace)
        parts = [
            "You are Buddhi, a local-only AI coding agent running via LiteRT-LM CLI.",
            f"Workspace: {workspace.resolve()}",
        ]
        if assets.rules:
            parts.append("## Workspace Rules")
            for rule in assets.rules[:6]:
                parts.append(f"### {rule.name}\n{rule.content[:400]}")
        if assets.skills:
            parts.append("## Available Skills")
            for skill in assets.skills[:20]:
                parts.append(f"- {skill.name}: {skill.description[:100]}")
        rendered = "\n\n".join(parts)
        if len(rendered) > MAX_SYSTEM_PROMPT_CHARS:
            rendered = rendered[:MAX_SYSTEM_PROMPT_CHARS] + "\n..."
        return rendered

    async def run_turn(
        self,
        *,
        thread_id: str,
        prompt: str,
        workspace: Path,
        model: str | None = None,
        goal_id: str | None = None,
    ) -> dict[str, Any]:
        default_model = (
            self._resolve_model()
            if self._resolve_model is not None
            else self.config.resolved_model_id
        )
        chosen_model = model or default_model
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
        hook_results = self.hook_gate.run_event(
            workspace, "SessionStart", {"thread_id": thread_id, "turn_id": turn.id}
        )
        for hook_res in hook_results:
            if hook_res.get("blocked"):
                await self.event_bus.emit(
                    "server.warning",
                    {
                        "code": "HOOK_BLOCKED",
                        "message": str(
                            hook_res.get("message")
                            or hook_res.get("reason")
                            or "Untrusted workspace hooks were blocked."
                        ),
                    },
                    thread_id=thread_id,
                    turn_id=turn.id,
                )

        cancel_event = asyncio.Event()
        self._active_turns[turn.id] = cancel_event
        goal_engine = GoalEngine(self.repos)
        active_goal = (
            self.repos.get_goal(goal_id)
            if goal_id
            else self.repos.get_active_goal(thread_id)
        )
        goal_ctx = GoalRuntimeContext(goal_engine, thread_id) if active_goal is not None else None
        use_cap_mode = self.config.capability_subgraph_mode and self.capabilities is not None
        meta_openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["inputSchema"],
                },
            }
            for t in CAPABILITY_META_TOOLS
        ]
        turn_tools = list(TOOL_SCHEMAS)
        if goal_ctx is not None:
            turn_tools.extend(GOAL_TOOL_SCHEMAS)
        if use_cap_mode:
            turn_tools.extend(meta_openai_tools)
        user_denied_approval = False

        cap_budget = self.config.capability_token_budget
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": self.build_system_prompt(
                    workspace,
                    prompt=prompt,
                    session_id=thread_id,
                    token_budget=cap_budget,
                ),
            },
            {"role": "user", "content": prompt},
        ]
        total_in = 0
        total_out = 0
        final_text = ""

        try:
            if self._ensure_runtime is not None:
                await self._ensure_runtime()

            for _ in range(MAX_TOOL_ROUNDS):
                if cancel_event.is_set():
                    break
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
                    if use_cap_mode and self.capabilities is not None:
                        cap_budget = max(256, cap_budget // 2)
                        self.capabilities.evict_hydrated_for_phase(thread_id)
                        self.capabilities.evict_hydrated_for_budget(thread_id, cap_budget)
                        messages[0] = {
                            "role": "system",
                            "content": self.build_system_prompt(
                                workspace,
                                prompt=prompt,
                                session_id=thread_id,
                                token_budget=cap_budget,
                            ),
                        }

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

                async def _emit_delta(chunk: str) -> None:
                    await self.event_bus.emit(
                        "item.delta",
                        {"thread_id": thread_id, "turn_id": turn.id, "delta": chunk},
                        thread_id=thread_id,
                        turn_id=turn.id,
                    )

                result = await self.litert_client.stream_chat(
                    model=chosen_model,
                    messages=messages,
                    tools=turn_tools,
                    on_delta=_emit_delta,
                    cancel_event=cancel_event,
                )
                total_in += result.prompt_tokens
                total_out += result.completion_tokens

                if cancel_event.is_set():
                    final_text = result.text
                    break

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
                    if goal_ctx is not None and tc.name in {
                        "get_goal",
                        "update_goal",
                        "propose_goal_checks",
                    }:
                        if tc.name == "get_goal":
                            g = goal_ctx.get_goal()
                            output: Any = g.model_dump() if g else None
                        elif tc.name == "update_goal":
                            output = goal_ctx.update_goal(
                                str(parsed_args.get("objective", ""))
                            ).model_dump()
                        else:
                            output = goal_ctx.propose_goal_checks(
                                str(parsed_args.get("command", "")),
                                str(parsed_args.get("reason", "")),
                            ).model_dump()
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
                            {
                                "role": "user",
                                "content": f"Tool {tc.name} output: {output_text[:4000]}",
                            }
                        )
                        continue
                    if (
                        use_cap_mode
                        and self.capabilities is not None
                        and tc.name in CAPABILITY_META_TOOL_NAMES
                    ):
                        from buddhi.app_server.protocol import RpcError

                        try:
                            meta_res = await dispatch_capability_meta_tool(
                                self.capabilities,
                                tc.name,
                                parsed_args,
                                session_id=thread_id,
                                thread_id=thread_id,
                            )
                        except RpcError as exc:
                            meta_res = {
                                "isError": True,
                                "content": [
                                    {"type": "text", "text": json.dumps({"error": exc.message})}
                                ],
                            }
                        output_text = json.dumps(meta_res or {})
                        self.repos.append_turn_item(
                            turn.id,
                            thread_id,
                            "tool_result",
                            output_text,
                            tool_name=tc.name,
                            call_id=tc.id,
                        )
                        messages.append(
                            {
                                "role": "user",
                                "content": f"Tool {tc.name} output: {output_text[:4000]}",
                            }
                        )
                        continue
                    allowed, reason = await self.approvals.request_approval(
                        thread_id=thread_id,
                        turn_id=turn.id,
                        call_id=tc.id,
                        tool_name=tc.name,
                        args=parsed_args,
                        workspace=workspace,
                    )
                    if not allowed:
                        user_denied_approval = True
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
                    output = await execute_tool(
                        tc.name, parsed_args, workspace, mcp_bridge=self.mcp_bridge
                    )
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

            if active_goal is not None:
                refreshed = self.repos.get_goal(active_goal.id)
                if refreshed is not None:
                    self.repos.update_goal(
                        refreshed.id, completed_turns=refreshed.completed_turns + 1
                    )
                    if (
                        "blocked" in final_text.lower()
                        and not goal_engine.can_self_block(
                            refreshed, user_denied_approval=user_denied_approval
                        )
                    ):
                        await self.event_bus.emit(
                            "server.warning",
                            {
                                "code": "GOAL_PREMATURE_SELF_BLOCK",
                                "message": (
                                    "Premature self-block rejected before 3 completed turns."
                                ),
                            },
                            thread_id=thread_id,
                            turn_id=turn.id,
                        )
            final_status = "interrupted" if cancel_event.is_set() else "passed"
            stop_reason = "interrupted" if cancel_event.is_set() else "completed"
            self.repos.complete_turn(
                turn.id,
                status=final_status,
                final_text=final_text,
                stop_reason=stop_reason,
                input_tokens=total_in,
                output_tokens=total_out,
            )
            await self.event_bus.emit(
                "thread.updated",
                {"thread_id": thread_id, "turn_id": turn.id, "status": stop_reason},
                thread_id=thread_id,
                turn_id=turn.id,
            )
            return {
                "thread_id": thread_id,
                "turn_id": turn.id,
                "status": final_status,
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
        finally:
            self._active_turns.pop(turn.id, None)
