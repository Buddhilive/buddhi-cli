"""Local Gemma 4 E4B LiteRT-LM CLI subprocess adapter and deterministic mock."""

from __future__ import annotations

import asyncio
import os
import shlex
import shutil
import subprocess
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Protocol

from buddhi.core.context_manager import PromptWindow

DEFAULT_MODEL_NAME = "gemma-4-e4b"
DEFAULT_INFERENCE_TIMEOUT_S = 120.0
MAX_STDOUT_BYTES = 1024 * 1024  # 1 MiB cap
_FORBIDDEN_ARG_TOKENS = frozenset({"&&", "||", ";", "|", ">", "<", ">>", "<<"})

_STRIPPED_ENV_EXACT = frozenset(
    {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"}
)
_STRIPPED_ENV_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET")

TokenCallback = Callable[[str], Awaitable[None] | None]


class LiteRTError(RuntimeError):
    """Raised when the local LiteRT-LM adapter cannot run or exceeds safety bounds."""


class ModelAdapter(Protocol):
    """Protocol implemented by ``LiteRTLMAdapter`` and ``MockLiteRTAdapter``."""

    model_name: str

    def is_available(self) -> tuple[bool, str]: ...

    async def generate(
        self,
        window: PromptWindow,
        *,
        on_token: TokenCallback | None = None,
        timeout: float = DEFAULT_INFERENCE_TIMEOUT_S,
    ) -> str: ...


def _format_prompt_window(window: PromptWindow) -> str:
    parts: list[str] = []
    for msg in window.messages:
        parts.append(f"<{msg.role}>\n{msg.content}\n</{msg.role}>")
    return "\n\n".join(parts)


def _parse_litert_args(raw_args: str, model_path: str) -> list[str]:
    """Parse ``BUDDHI_LITERT_ARGS`` safely without shell invocation."""
    stripped = raw_args.strip()
    if not stripped:
        return ["--model", model_path]
    argv = shlex.split(stripped, posix=(os.name != "nt"))
    resolved: list[str] = []
    for token in argv:
        if os.name == "nt" and len(token) >= 2 and token[0] == '"' and token[-1] == '"':
            token = token[1:-1].replace('\\"', '"')
        if token in _FORBIDDEN_ARG_TOKENS or "`" in token or "$(" in token:
            raise LiteRTError(
                f"Forbidden shell metacharacter in BUDDHI_LITERT_ARGS: {token!r}"
            )
        resolved.append(token.replace("{model}", model_path))
    return resolved


def _sanitized_child_env() -> dict[str, str]:
    clean: dict[str, str] = {}
    for key, value in os.environ.items():
        if key in _STRIPPED_ENV_EXACT:
            continue
        upper = key.upper()
        if any(upper.endswith(suffix) for suffix in _STRIPPED_ENV_SUFFIXES):
            continue
        clean[key] = value
    return clean


async def _emit_token(callback: TokenCallback | None, chunk: str) -> None:
    if callback is None or not chunk:
        return
    res = callback(chunk)
    if asyncio.iscoroutine(res):
        await res


class LiteRTLMAdapter:
    """Invokes the local LiteRT-LM CLI binary with zero external network calls."""

    def __init__(
        self,
        *,
        bin_path: str | None = None,
        model_path: str | None = None,
        args_template: str | None = None,
        model_name: str = DEFAULT_MODEL_NAME,
    ) -> None:
        self._bin_override = bin_path
        self._model_override = model_path
        self._args_override = args_template
        self.model_name = model_name
        self._cached_version: tuple[bool, str] | None = None

    def _resolve_args(self, model_path: str) -> list[str]:
        raw_args = (
            self._args_override
            if self._args_override is not None
            else os.environ.get("BUDDHI_LITERT_ARGS", "")
        )
        return _parse_litert_args(raw_args, model_path)

    def probe_version(self, *, timeout: float = 5.0) -> tuple[bool, str]:
        """Run a lightweight ``--version`` (fallback ``--help``) probe on the CLI binary."""
        if self._cached_version is not None:
            return self._cached_version
        raw_bin, _ = self._resolve_paths()
        if not raw_bin:
            return False, "BUDDHI_LITERT_BIN is not set."
        exe = shutil.which(raw_bin) or (raw_bin if Path(raw_bin).is_file() else None)
        if not exe:
            return False, f"BUDDHI_LITERT_BIN executable not found: {raw_bin}"
        env = _sanitized_child_env()
        for flag in ("--version", "--help"):
            try:
                proc = subprocess.run(
                    [exe, flag],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                    env=env,
                    check=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                self._cached_version = (False, f"Probe failed: {exc}")
                return self._cached_version
            if proc.returncode == 0:
                first_line = (proc.stdout or proc.stderr or "").strip().splitlines()
                summary = first_line[0][:200] if first_line else f"ok ({flag})"
                self._cached_version = (True, summary)
                return self._cached_version
        self._cached_version = (False, "LiteRT-LM CLI probe returned non-zero status.")
        return self._cached_version

    def _resolve_paths(self) -> tuple[str, str]:
        raw_bin = (
            self._bin_override
            if self._bin_override is not None
            else os.environ.get("BUDDHI_LITERT_BIN", "")
        ).strip()
        raw_model = (
            self._model_override
            if self._model_override is not None
            else os.environ.get("BUDDHI_MODEL_PATH", "")
        ).strip()
        return raw_bin, raw_model

    def is_available(self) -> tuple[bool, str]:
        """Verify local LiteRT-LM binary and Gemma 4 E4B model path exist."""
        raw_bin, raw_model = self._resolve_paths()
        if not raw_bin:
            return (
                False,
                "BUDDHI_LITERT_BIN is not set. Set it to the local LiteRT-LM CLI executable.",
            )
        resolved_bin = shutil.which(raw_bin)
        if resolved_bin is None and not Path(raw_bin).is_file():
            return (
                False,
                f"BUDDHI_LITERT_BIN executable not found: {raw_bin}",
            )
        if not raw_model:
            return (
                False,
                "BUDDHI_MODEL_PATH is not set. Set it to the local Gemma 4 E4B model file.",
            )
        if not Path(raw_model).is_file():
            return (
                False,
                f"BUDDHI_MODEL_PATH model file not found: {raw_model}",
            )
        return True, resolved_bin or raw_bin

    async def generate(
        self,
        window: PromptWindow,
        *,
        on_token: TokenCallback | None = None,
        timeout: float = DEFAULT_INFERENCE_TIMEOUT_S,
    ) -> str:
        """Run LiteRT-LM CLI over stdin within ``window.max_token_budget`` and stream stdout."""
        if window.total_tokens > window.max_token_budget:
            raise LiteRTError(
                f"Prompt window ({window.total_tokens} tokens) exceeds "
                f"max_token_budget ({window.max_token_budget})."
            )

        ok, detail = self.is_available()
        if not ok:
            raise LiteRTError(detail)

        raw_bin, raw_model = self._resolve_paths()
        exe = shutil.which(raw_bin) or raw_bin
        cli_args = self._resolve_args(raw_model)
        prompt_bytes = _format_prompt_window(window).encode("utf-8")

        proc = await asyncio.create_subprocess_exec(
            exe,
            *cli_args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=_sanitized_child_env(),
        )

        assert proc.stdin is not None
        assert proc.stdout is not None
        assert proc.stderr is not None

        chunks: list[bytes] = []
        total_bytes = 0

        async def _stream_stdout() -> None:
            nonlocal total_bytes
            assert proc.stdout is not None
            while True:
                data = await proc.stdout.read(1024)
                if not data:
                    break
                total_bytes += len(data)
                if total_bytes > MAX_STDOUT_BYTES:
                    raise LiteRTError(
                        f"LiteRT-LM output exceeded {MAX_STDOUT_BYTES} byte cap."
                    )
                chunks.append(data)
                await _emit_token(on_token, data.decode("utf-8", errors="replace"))

        try:
            proc.stdin.write(prompt_bytes)
            await proc.stdin.drain()
            proc.stdin.close()
            await asyncio.wait_for(_stream_stdout(), timeout=timeout)
            rc = await asyncio.wait_for(proc.wait(), timeout=5.0)
        except asyncio.TimeoutError as exc:
            await _terminate_process(proc)
            raise LiteRTError(
                f"LiteRT-LM inference timed out after {timeout}s."
            ) from exc
        except BaseException:
            await _terminate_process(proc)
            raise

        if rc != 0:
            err_bytes = await proc.stderr.read()
            err_text = err_bytes.decode("utf-8", errors="replace").strip()
            raise LiteRTError(f"LiteRT-LM exited with code {rc}: {err_text[:500]}")

        return b"".join(chunks).decode("utf-8", errors="replace")


async def _terminate_process(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=3.0)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            return
        await proc.wait()


class MockLiteRTAdapter:
    """Deterministic adapter for unit/CI testing without LiteRT-LM weights."""

    def __init__(
        self,
        responses: Sequence[str | Exception] = (),
        *,
        responder: Callable[[PromptWindow, int], str] | None = None,
        chunk_size: int = 16,
        gate: asyncio.Event | None = None,
        model_name: str = DEFAULT_MODEL_NAME,
        available: bool = True,
        unavailable_reason: str = "MockLiteRTAdapter configured unavailable",
    ) -> None:
        self._responses = list(responses)
        self._responder = responder
        self._chunk_size = max(1, chunk_size)
        self._gate = gate
        self.model_name = model_name
        self._available = available
        self._unavailable_reason = unavailable_reason
        self.calls: list[PromptWindow] = []

    def is_available(self) -> tuple[bool, str]:
        if not self._available:
            return False, self._unavailable_reason
        return True, "mock"

    async def generate(
        self,
        window: PromptWindow,
        *,
        on_token: TokenCallback | None = None,
        timeout: float = DEFAULT_INFERENCE_TIMEOUT_S,
    ) -> str:
        del timeout
        if window.total_tokens > window.max_token_budget:
            raise LiteRTError(
                f"Prompt window ({window.total_tokens} tokens) exceeds "
                f"max_token_budget ({window.max_token_budget})."
            )
        idx = len(self.calls)
        self.calls.append(window)

        if self._gate is not None:
            await self._gate.wait()

        if self._responder is not None:
            text = self._responder(window, idx)
        elif idx < len(self._responses):
            item = self._responses[idx]
            if isinstance(item, Exception):
                raise item
            text = item
        elif self._responses:
            last = self._responses[-1]
            if isinstance(last, Exception):
                raise last
            text = last
        else:
            text = ""

        for start in range(0, len(text), self._chunk_size):
            await _emit_token(on_token, text[start : start + self._chunk_size])
        return text
