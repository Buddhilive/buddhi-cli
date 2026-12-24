"""Input validation, path sanitization, SSRF guardrails, and FTS5 escaping."""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

from buddhi.core.config import (
    MAX_BODY_BYTES,
    MAX_RESOURCES_PER_CAPABILITY,
    MAX_SINGLE_RESOURCE_BYTES,
    MAX_TOTAL_CAPABILITY_BYTES,
)
from buddhi.core.models import CAPABILITY_TYPES

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
SCOPE_REPO_RE = re.compile(r"^repo:[a-z0-9_-]{4,64}$")
FTS_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")

WINDOWS_RESERVED: frozenset[str] = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)

ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "text/markdown",
        "text/plain",
        "application/json",
        "application/x-yaml",
        "text/yaml",
    }
)

SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN [A-Z ]+ PRIVATE KEY-----"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(?:postgres|mysql|mongodb)://[^\s:@]+:[^\s@]+@"),
)


class ValidationError(ValueError):
    """Raised when capability data, paths, URIs, or URLs fail validation."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def validate_capability_name(name: str) -> str:
    """Validate strict slug rules and block Windows reserved device names."""
    if not isinstance(name, str) or not SLUG_RE.match(name):
        raise ValidationError(
            "invalid_name",
            f"Capability name {name!r} must match {SLUG_RE.pattern}.",
        )
    if name.casefold() in WINDOWS_RESERVED:
        raise ValidationError(
            "reserved_name",
            f"Capability name {name!r} is a reserved Windows device name.",
        )
    return name


def validate_capability_type(cap_type: str) -> str:
    """Validate capability type against the closed allowlist."""
    if cap_type not in CAPABILITY_TYPES:
        raise ValidationError(
            "invalid_type",
            f"Capability type {cap_type!r} must be one of {CAPABILITY_TYPES}.",
        )
    return cap_type


def validate_scope(scope: str) -> str:
    """Validate exact `global` or `repo:<id>` scope string."""
    if scope == "global" or SCOPE_REPO_RE.match(scope):
        return scope
    raise ValidationError(
        "invalid_scope",
        f"Scope {scope!r} must be 'global' or match {SCOPE_REPO_RE.pattern}.",
    )


def validate_resource_path(rel_path: str) -> str:
    """Normalize and validate an embedded resource relative POSIX path."""
    if not rel_path or "\x00" in rel_path or "\r" in rel_path or "\n" in rel_path:
        raise ValidationError("invalid_resource_path", "Empty or control-char resource path.")
    if "\\" in rel_path or rel_path.startswith("/") or ":" in rel_path:
        raise ValidationError(
            "invalid_resource_path",
            f"Resource path {rel_path!r} must be relative POSIX without drive letters or colons.",
        )
    posix = PurePosixPath(rel_path)
    parts = posix.parts
    if not parts or len(parts) > 4:
        raise ValidationError(
            "invalid_resource_path",
            f"Resource path {rel_path!r} must be 1..3 subdirectories deep.",
        )
    for part in parts:
        if part in {".", ".."} or part.endswith((".", " ")):
            raise ValidationError(
                "invalid_resource_path",
                f"Invalid path segment {part!r} in {rel_path!r}.",
            )
        stem = part.split(".", 1)[0].casefold()
        if stem in WINDOWS_RESERVED:
            raise ValidationError(
                "invalid_resource_path",
                f"Reserved Windows name {part!r} in {rel_path!r}.",
            )
    return str(posix)


def validate_mime_type(mime_type: str) -> str:
    """Validate MIME type against text allowlist."""
    if mime_type not in ALLOWED_MIME_TYPES:
        raise ValidationError(
            "invalid_mime",
            f"MIME type {mime_type!r} not in allowlist {sorted(ALLOWED_MIME_TYPES)}.",
        )
    return mime_type


def validate_capability_payload(
    *,
    body: str,
    resources: dict[str, bytes] | None = None,
    check_secrets: bool = False,
) -> None:
    """Enforce UTF-8 byte caps, NUL checks, resource count, and optional secret scan."""
    body_bytes = body.encode("utf-8")
    if b"\x00" in body_bytes:
        raise ValidationError("binary_payload", "Capability body must not contain NUL bytes.")
    if len(body_bytes) > MAX_BODY_BYTES:
        raise ValidationError(
            "body_too_large",
            f"Body size {len(body_bytes)} exceeds limit {MAX_BODY_BYTES} bytes.",
        )

    total_bytes = len(body_bytes)
    if resources:
        if len(resources) > MAX_RESOURCES_PER_CAPABILITY:
            raise ValidationError(
                "too_many_resources",
                f"Resource count {len(resources)} exceeds limit {MAX_RESOURCES_PER_CAPABILITY}.",
            )
        for rel_path, content in resources.items():
            validate_resource_path(rel_path)
            if b"\x00" in content:
                raise ValidationError(
                    "binary_payload",
                    f"Resource {rel_path!r} must not contain NUL bytes.",
                )
            if len(content) > MAX_SINGLE_RESOURCE_BYTES:
                raise ValidationError(
                    "resource_too_large",
                    f"Resource {rel_path!r} ({len(content)} bytes) exceeds "
                    f"{MAX_SINGLE_RESOURCE_BYTES}.",
                )
            total_bytes += len(content)

    if total_bytes > MAX_TOTAL_CAPABILITY_BYTES:
        raise ValidationError(
            "payload_too_large",
            f"Total capability size {total_bytes} exceeds limit {MAX_TOTAL_CAPABILITY_BYTES}.",
        )

    if check_secrets:
        for pat in SECRET_PATTERNS:
            if pat.search(body):
                raise ValidationError(
                    "secret_detected",
                    "Refusing to persist potential secret into global capability.",
                )


def sanitize_fts_query(raw_query: str) -> str:
    """Convert raw user/agent text into a safe FTS5 OR-token MATCH query."""
    tokens = [tok.lower() for tok in FTS_TOKEN_RE.findall(raw_query)]
    if not tokens:
        return ""
    deduped = list(dict.fromkeys(tokens))[:24]
    return " OR ".join(f'"{tok}"' for tok in deduped)


def decode_uri_segment(segment: str) -> str:
    """URL-decode a single URI segment exactly once and reject path separators."""
    decoded = unquote(segment)
    if "/" in decoded or "\\" in decoded or "\x00" in decoded or ".." in decoded:
        raise ValidationError("invalid_uri", f"Invalid URI segment: {segment!r}.")
    return decoded


def validate_loopback_http_url(base_url: str) -> tuple[str, str, int]:
    """Validate localhost-only HTTP endpoint against SSRF and DNS rebinding.

    Returns `(scheme, resolved_loopback_ip, port)`.
    """
    parsed = urlparse(base_url)
    if parsed.scheme != "http":
        raise ValidationError("invalid_url", f"Only http:// loopback allowed, got {parsed.scheme}.")
    if parsed.username or parsed.password:
        raise ValidationError("invalid_url", "Credentials in embedding endpoint URL are forbidden.")
    host = parsed.hostname
    if not host or host.casefold() not in {"127.0.0.1", "::1", "localhost"}:
        raise ValidationError(
            "ssrf_blocked",
            f"Embedding endpoint host {host!r} must be localhost, 127.0.0.1, or ::1.",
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
        addr = info[4][0]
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
