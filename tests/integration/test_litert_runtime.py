"""Tests for LiteRT-LM CLI wrapper config generation, missing binary, and SSE client."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from buddhi.config import BuddhiConfig
from buddhi.runtime.litert_client import LiteRTClient
from buddhi.runtime.litert_manager import LiteRTManager, LiteRTNotFoundError


def test_missing_litert_binary_raises_actionable_error(isolated_env: dict[str, Path]) -> None:
    cfg = BuddhiConfig()
    mgr = LiteRTManager(cfg)
    with patch("shutil.which", return_value=None):
        with pytest.raises(LiteRTNotFoundError, match="uv tool install litert-lm"):
            mgr.resolve_binary()


def test_write_isolated_config_uses_buddhi_path(isolated_env: dict[str, Path]) -> None:
    cfg = BuddhiConfig(litert_backend="gpu", speculative_decoding=True)
    mgr = LiteRTManager(cfg)
    path = mgr.write_config(backend="cpu")
    assert path == cfg.litert_config_path
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["backend"] == "cpu"
    assert data["enable_speculative_decoding"] is True
    assert data["default_model_repo"] == cfg.default_model_repo


async def test_litert_client_parses_sse_stream() -> None:
    sse_payload = (
        'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"world"}}]}\n\n'
        "data: [DONE]\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=sse_payload)

    transport = httpx.MockTransport(handler)
    client = LiteRTClient("http://127.0.0.1:8080", transport=transport)
    chunks: list[str] = []
    result = await client.stream_chat(
        model="gemma-4-E4B-it",
        messages=[{"role": "user", "content": "hi"}],
        on_delta=chunks.append,
    )
    await client.aclose()
    assert "".join(chunks) == "Hello world"
    assert result.text == "Hello world"
