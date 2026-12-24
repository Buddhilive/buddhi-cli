"""Optional local LiteRT-LM Serve (`/v1/embeddings`) provider with SSRF guardrails."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from buddhi.core.config import MAX_EMBEDDING_RESPONSE_BYTES
from buddhi.core.security import ValidationError, validate_loopback_http_url


class EmbeddingProvider(Protocol):
    """Protocol implemented by local embedding backends."""

    model: str

    def embed_query(self, query: str) -> tuple[list[float] | None, str | None]: ...

    def embed_document(self, title: str, text: str) -> tuple[list[float] | None, str | None]: ...


@dataclass(slots=True)
class LiteRTLMEmbeddingProvider:
    """Calls a user-run local `litert-lm serve` OpenAI-compatible `/v1/embeddings` endpoint.

    Uses Python stdlib HTTP with loopback-only SSRF validation, proxies disabled,
    redirects blocked, and strict fail-open semantics.
    """

    base_url: str
    model: str = "embeddinggemma-2"
    connect_timeout: float = 0.5
    read_timeout: float = 1.5

    def _call(self, text: str) -> tuple[list[float] | None, str | None]:
        try:
            scheme, loopback_ip, port = validate_loopback_http_url(self.base_url)
        except ValidationError as exc:
            return None, f"embedding url rejected: {exc.message}"

        host_part = f"[{loopback_ip}]" if ":" in loopback_ip else loopback_ip
        url = f"{scheme}://{host_part}:{port}/v1/embeddings"
        payload = json.dumps({"model": self.model, "input": text}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )

        # Disable system proxies and redirects for strict loopback-only safety
        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
                raise urllib.error.HTTPError(newurl, code, "redirects forbidden", headers, fp)

        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            _NoRedirect(),
        )
        timeout = max(self.connect_timeout, self.read_timeout)
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read(MAX_EMBEDDING_RESPONSE_BYTES + 1)
                if len(raw) > MAX_EMBEDDING_RESPONSE_BYTES:
                    return None, "embedding response exceeded 1 MiB cap"
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            return None, f"litert-lm unavailable: {exc}"

        try:
            data = json.loads(raw.decode("utf-8"))
            vec = data["data"][0]["embedding"]
            if not isinstance(vec, list) or not vec:
                return None, "invalid embedding payload structure"
            floats = [float(x) for x in vec]
            if any(not math.isfinite(x) for x in floats):
                return None, "embedding contains non-finite values"
            return floats, None
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            return None, f"failed to parse embedding response: {exc}"

    def embed_query(self, query: str) -> tuple[list[float] | None, str | None]:
        """Apply EmbeddingGemma query prefix and embed."""
        return self._call(f"task: search result | query: {query}")

    def embed_document(self, title: str, text: str) -> tuple[list[float] | None, str | None]:
        """Apply EmbeddingGemma document indexing prefix and embed."""
        return self._call(f"title: {title} | text: {text}")


def cosine_similarity(a: list[float], norm_a: float, b: list[float], norm_b: float) -> float:
    """Compute cosine similarity between two vectors with precomputed L2 norms."""
    if not a or not b or len(a) != len(b) or norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (norm_a * norm_b)
