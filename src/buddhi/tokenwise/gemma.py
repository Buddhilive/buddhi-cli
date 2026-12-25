"""Optional Gemma 4 local model client via warm LiteRT-LM Serve OpenAI-compatible API."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from buddhi.core.config import DEFAULT_LITERT_BASE_URL
from buddhi.tokenwise.filters import is_error_line
from buddhi.tokenwise.litert import ensure_litert_server
from buddhi.tokenwise.tokens import count_tokens

DEFAULT_GEMMA_MODEL = "gemma4-e2b"
DEFAULT_GEMMA_TIMEOUT = 6.0
DEFAULT_GEMMA_MIN_RAW_TOKENS = 4000
DEFAULT_GEMMA_MIN_DET_TOKENS = 1500
_MAX_PROMPT_CHARS = 18000


@dataclass(slots=True)
class GemmaConfig:
    enabled: bool
    base_url: str
    model: str
    timeout: float
    min_raw_tokens: int
    min_det_tokens: int
    auto_start: bool = True


def load_gemma_config() -> GemmaConfig:
    raw_enabled = os.environ.get("BUDDHI_TOKENWISE_GEMMA", "1").strip().lower()
    enabled = raw_enabled not in {"0", "false", "no", "off"}
    raw_auto = os.environ.get("BUDDHI_LITERT_AUTOSTART", "1").strip().lower()
    auto_start = raw_auto not in {"0", "false", "no", "off"}
    base_url = (
        (
            os.environ.get("BUDDHI_TOKENWISE_GEMMA_URL")
            or os.environ.get("BUDDHI_LITERT_URL")
            or DEFAULT_LITERT_BASE_URL
        )
        .strip()
        .rstrip("/")
    )
    model = os.environ.get("BUDDHI_TOKENWISE_GEMMA_MODEL", DEFAULT_GEMMA_MODEL).strip()
    try:
        timeout = float(
            os.environ.get("BUDDHI_TOKENWISE_GEMMA_TIMEOUT", str(DEFAULT_GEMMA_TIMEOUT))
        )
    except ValueError:
        timeout = DEFAULT_GEMMA_TIMEOUT
    try:
        min_raw = int(
            os.environ.get("BUDDHI_TOKENWISE_GEMMA_MIN_RAW", str(DEFAULT_GEMMA_MIN_RAW_TOKENS))
        )
    except ValueError:
        min_raw = DEFAULT_GEMMA_MIN_RAW_TOKENS
    try:
        min_det = int(
            os.environ.get("BUDDHI_TOKENWISE_GEMMA_MIN_DET", str(DEFAULT_GEMMA_MIN_DET_TOKENS))
        )
    except ValueError:
        min_det = DEFAULT_GEMMA_MIN_DET_TOKENS
    return GemmaConfig(
        enabled=enabled,
        base_url=base_url,
        model=model,
        timeout=max(0.5, timeout),
        min_raw_tokens=max(1, min_raw),
        min_det_tokens=max(1, min_det),
        auto_start=auto_start,
    )


def _chat_completion(
    cfg: GemmaConfig,
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 700,
    temperature: float = 0.0,
    timeout: float | None = None,
) -> tuple[str | None, str | None]:
    """Call OpenAI-compatible /v1/chat/completions on warm litert-lm serve.

    Checks `/v1/models` on `cfg.base_url` first and lazily spawns at most one
    detached `litert-lm serve` process if unreachable. Returns (content, error_reason).
    """
    if not cfg.enabled:
        return None, "disabled"
    selected_model, server_err = ensure_litert_server(
        cfg.base_url,
        cfg.model,
        auto_start=cfg.auto_start,
    )
    if selected_model is None:
        return None, server_err or "server_unreachable"

    url = f"{cfg.base_url}/v1/chat/completions"
    body = json.dumps(
        {
            "model": selected_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    eff_timeout = cfg.timeout if timeout is None else max(0.5, timeout)
    try:
        with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
            raw = resp.read(256 * 1024).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return None, f"http_{exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError):
        return None, "server_unreachable"
    except Exception as exc:
        return None, type(exc).__name__

    try:
        data = json.loads(raw)
        choices = data.get("choices") or []
        if not choices:
            return None, "empty_choices"
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "").strip()
        if not content:
            return None, "empty_content"
        return content, None
    except Exception:
        return None, "invalid_json"


def summarize_with_gemma(
    text: str,
    *,
    command: str = "",
    det_tokens: int,
    cfg: GemmaConfig | None = None,
) -> tuple[str | None, str | None]:
    """Summarize large already-filtered output with Gemma 4 via litert-lm serve.

    Validates that output is strictly shorter than `det_tokens` and preserves
    error presence. Returns (summary, fallback_reason).
    """
    resolved = cfg or load_gemma_config()
    if not resolved.enabled:
        return None, "disabled"

    excerpt = text
    if len(excerpt) > _MAX_PROMPT_CHARS:
        head = _MAX_PROMPT_CHARS * 2 // 3
        tail = _MAX_PROMPT_CHARS - head
        excerpt = excerpt[:head] + "\n... [excerpt middle omitted] ...\n" + excerpt[-tail:]

    had_errors = any(is_error_line(ln) for ln in text.splitlines())
    prompt = (
        "Compress the following CLI tool output for a coding agent. "
        "Keep ALL errors, failures, file paths with line numbers, "
        "and final status/counts verbatim. "
        "Drop repetitive noise and boilerplate. Be concise and factual.\n\n"
        f"Command: {command[:200]}\n"
        f"Output:\n{excerpt}"
    )
    content, err = _chat_completion(
        resolved,
        [{"role": "user", "content": prompt}],
        max_tokens=min(900, max(200, det_tokens // 2)),
        temperature=0.0,
    )
    if content is None:
        return None, err

    out_tokens = count_tokens(content)
    if out_tokens >= det_tokens:
        return None, "not_shorter"
    if had_errors and not any(is_error_line(ln) for ln in content.splitlines()):
        return None, "dropped_errors"
    return content, None


def draft_rule_with_gemma(
    command_sig: str,
    samples: list[str],
    *,
    cfg: GemmaConfig | None = None,
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Ask Gemma 4 to propose a JSON regex filter rule for a command signature."""
    resolved = cfg or load_gemma_config()
    if not resolved.enabled or not samples:
        return None

    packed: list[str] = []
    for idx, sample in enumerate(samples[:3], 1):
        packed.append(f"--- SAMPLE {idx} ---\n{sample[:2500]}")
    prompt = (
        "Propose a minimal JSON filter rule to remove repetitive boilerplate lines from "
        f"command `{command_sig}` outputs while NEVER dropping errors, failures, or tracebacks. "
        "Respond with ONLY a valid JSON object matching:\n"
        '{"drop_patterns": ["regex1"], "keep_patterns": ["regex2"], '
        '"head_lines": 20, "tail_lines": 25, "notes": "short reason"}\n\n' + "\n".join(packed)
    )
    content, err = _chat_completion(
        resolved,
        [{"role": "user", "content": prompt}],
        max_tokens=400,
        temperature=0.0,
        timeout=timeout,
    )
    if content is None or err is not None:
        return None

    match = re.search(r"\{.*\}", content, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
        if not isinstance(parsed, dict):
            return None
        return parsed
    except (json.JSONDecodeError, ValueError):
        return None
