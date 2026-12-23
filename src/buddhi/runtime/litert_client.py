"""Async OpenAI-compatible SSE client for the local LiteRT-LM server."""

from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class ToolCallDelta:
    id: str
    name: str
    arguments: str


@dataclass
class ChatResult:
    text: str
    tool_calls: list[ToolCallDelta] = field(default_factory=list)
    finish_reason: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0


class LiteRTClient:
    """Streams chat completions from the local `litert-lm serve` HTTP endpoint."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_s: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(connect=5.0, read=timeout_s, write=30.0, pool=5.0),
            transport=transport,
        )

    async def list_models(self) -> list[dict[str, Any]]:
        resp = await self._client.get("/v1/models")
        resp.raise_for_status()
        payload = resp.json()
        data = payload.get("data", [])
        return data if isinstance(data, list) else []

    async def stream_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        on_delta: Callable[[str], Any] | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> ChatResult:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            body["tools"] = tools

        parts: list[str] = []
        tool_accum: dict[int, ToolCallDelta] = {}
        finish_reason: str | None = None

        async with self._client.stream("POST", "/v1/chat/completions", json=body) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if cancel_event is not None and cancel_event.is_set():
                    finish_reason = "interrupted"
                    break
                if not line or not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if raw == "[DONE]":
                    break
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if isinstance(chunk, dict) and chunk.get("error"):
                    err = chunk["error"]
                    msg = (
                        str(err.get("message") or err)
                        if isinstance(err, dict)
                        else str(err)
                    )
                    raise RuntimeError(f"LiteRT-LM stream error: {msg}")
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                choice = choices[0]
                if choice.get("finish_reason"):
                    finish_reason = str(choice["finish_reason"])
                delta = choice.get("delta") or {}
                content = delta.get("content")
                if isinstance(content, str) and content:
                    parts.append(content)
                    if on_delta is not None:
                        res = on_delta(content)
                        if inspect.isawaitable(res):
                            await res
                for tc in delta.get("tool_calls") or []:
                    idx = int(tc.get("index", 0))
                    fn = tc.get("function") or {}
                    existing = tool_accum.get(idx)
                    if existing is None:
                        tool_accum[idx] = ToolCallDelta(
                            id=str(tc.get("id") or f"call_{idx}"),
                            name=str(fn.get("name") or ""),
                            arguments=str(fn.get("arguments") or ""),
                        )
                    else:
                        if fn.get("name"):
                            existing.name += str(fn["name"])
                        if fn.get("arguments"):
                            existing.arguments += str(fn["arguments"])

        full_text = "".join(parts)
        est_prompt = max(1, sum(len(str(m.get("content", ""))) for m in messages) // 4)
        est_completion = max(1, len(full_text) // 4) if full_text else 0
        return ChatResult(
            text=full_text,
            tool_calls=list(tool_accum.values()),
            finish_reason=finish_reason,
            prompt_tokens=est_prompt,
            completion_tokens=est_completion,
        )

    async def aclose(self) -> None:
        await self._client.aclose()
