"""Unit tests for ``buddhi.daemon.litert_adapter`` (US1 / SC-001)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from buddhi.core.context_manager import PromptMessage, PromptWindow
from buddhi.daemon.litert_adapter import LiteRTError, LiteRTLMAdapter, MockLiteRTAdapter


def _make_window(
    content: str = "hello", total_tokens: int = 10, budget: int = 8000
) -> PromptWindow:
    return PromptWindow(
        messages=[
            PromptMessage(role="user", content=content, token_count=total_tokens)
        ],
        total_tokens=total_tokens,
        max_token_budget=budget,
    )


def test_litert_missing_binary_and_model_fail_fast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("BUDDHI_LITERT_BIN", raising=False)
    monkeypatch.delenv("BUDDHI_MODEL_PATH", raising=False)

    adapter = LiteRTLMAdapter()
    ok, detail = adapter.is_available()
    assert ok is False
    assert "BUDDHI_LITERT_BIN" in detail

    with pytest.raises(LiteRTError, match="BUDDHI_LITERT_BIN"):
        asyncio.run(adapter.generate(_make_window()))

    fake_bin = tmp_path / "litert_bin"
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    adapter2 = LiteRTLMAdapter(
        bin_path=str(fake_bin), model_path=str(tmp_path / "missing.task")
    )
    ok2, detail2 = adapter2.is_available()
    assert ok2 is False
    assert "BUDDHI_MODEL_PATH" in detail2


def test_litert_rejects_window_over_budget(tmp_path: Path) -> None:
    fake_bin = tmp_path / "litert_bin"
    fake_model = tmp_path / "model.task"
    fake_bin.write_text("x", encoding="utf-8")
    fake_model.write_text("y", encoding="utf-8")
    adapter = LiteRTLMAdapter(bin_path=str(fake_bin), model_path=str(fake_model))

    overflow = _make_window(content="x" * 100, total_tokens=8001, budget=8000)
    with pytest.raises(LiteRTError, match="8000"):
        asyncio.run(adapter.generate(overflow))


def test_mock_adapter_streams_chunks_and_records_invocations() -> None:
    chunks: list[str] = []

    async def on_token(chunk: str) -> None:
        chunks.append(chunk)

    adapter = MockLiteRTAdapter(
        responses=["alpha beta gamma delta"],
        chunk_size=5,
    )
    win = _make_window("prompt text", total_tokens=4)
    out = asyncio.run(adapter.generate(win, on_token=on_token))

    assert out == "alpha beta gamma delta"
    assert "".join(chunks) == out
    assert len(chunks) > 1
    assert len(adapter.calls) == 1
    assert adapter.calls[0].total_tokens == 4


def test_mock_adapter_event_gate_releases_deterministically() -> None:
    async def run() -> str:
        gate = asyncio.Event()
        adapter = MockLiteRTAdapter(responses=["gated-output"], gate=gate)
        task = asyncio.create_task(adapter.generate(_make_window()))
        await asyncio.sleep(0)
        assert not task.done()
        gate.set()
        return await task

    assert asyncio.run(run()) == "gated-output"
