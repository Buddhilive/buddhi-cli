"""Input validation, SSRF guardrails, and FTS5 query escaping."""

from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")


class ValidationError(ValueError):
    """Raised when inputs, paths, or URLs fail validation."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def sanitize_fts_query(raw_query: str) -> str:
    """Convert raw user/agent text into a safe FTS5 OR-token MATCH query."""
    tokens = [tok.lower() for tok in FTS_TOKEN_RE.findall(raw_query)]
    if not tokens:
        return ""
    deduped = list(dict.fromkeys(tokens))[:24]
    return " OR ".join(f'"{tok}"' for tok in deduped)


def validate_loopback_http_url(base_url: str) -> tuple[str, str, int]:
    """Validate localhost-only HTTP endpoint against SSRF and DNS rebinding.

    Returns `(scheme, resolved_loopback_ip, port)`.
    """
    parsed = urlparse(base_url)
    if parsed.scheme != "http":
        raise ValidationError("invalid_url", f"Only http:// loopback allowed, got {parsed.scheme}.")
    if parsed.username or parsed.password:
        raise ValidationError("invalid_url", "Credentials in endpoint URL are forbidden.")
    host = parsed.hostname
    if not host or host.casefold() not in {"127.0.0.1", "::1", "localhost"}:
        raise ValidationError(
            "ssrf_blocked",
            f"Endpoint host {host!r} must be localhost, 127.0.0.1, or ::1.",
        )
    port = parsed.port or 80
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValidationError("resolve_failed", f"Failed to resolve {host}: {exc}") from exc
    if not infos:
        raise ValidationError("resolve_failed", f"No addresses resolved for {host}.")

    loopback_ip: str | None = None
    for info in infos:
        addr = str(info[4][0])
        ip = ipaddress.ip_address(addr)
        if not ip.is_loopback:
            raise ValidationError(
                "ssrf_blocked",
                f"Resolved non-loopback IP {addr} for {host!r}.",
            )
        if loopback_ip is None:
            loopback_ip = addr
    assert loopback_ip is not None
    return parsed.scheme, loopback_ip, port
