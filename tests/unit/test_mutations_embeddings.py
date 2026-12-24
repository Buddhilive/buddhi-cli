"""Unit tests for mutation safety caps, cycle detection, and LiteRT-LM SSRF guards."""

from __future__ import annotations

from pathlib import Path

import pytest

from buddhi.capabilities.embeddings import LiteRTLMEmbeddingProvider
from buddhi.core.config import MAX_RESOURCES_PER_CAPABILITY
from buddhi.core.models import CapabilityEdge
from buddhi.core.security import (
    ValidationError,
    sanitize_fts_query,
    validate_loopback_http_url,
    validate_resource_path,
)


def test_resource_path_and_fts_sanitization() -> None:
    assert validate_resource_path("refs/guide.md") == "refs/guide.md"
    for bad in ("../escape.md", "/abs.md", "C:/win.md", "a\\b.md", "CON.md"):
        with pytest.raises(ValidationError):
            validate_resource_path(bad)
    assert sanitize_fts_query('foo "bar" NEAR/3 baz:prefix') == '"foo" OR "bar" OR "near" OR "3" OR "baz" OR "prefix"'


def test_mutation_caps_and_cycle_rejection(tmp_path: Path) -> None:
    from buddhi.capabilities.store import CapabilityStore

    store = CapabilityStore(tmp_path / "cap.db")
    # Resource count cap
    too_many = {f"r{i}.md": ("text/markdown", b"ok") for i in range(MAX_RESOURCES_PER_CAPABILITY + 1)}
    with pytest.raises(ValidationError) as exc:
        store.upsert_capability(
            name="overcap", cap_type="skill", summary="too many", body="x", resources=too_many
        )
    assert exc.value.code == "too_many_resources"

    # Builtin protection against agent-staged overwrite
    store.upsert_capability(
        name="core-rule", cap_type="rule", scope="global", summary="builtin", body="b", origin="builtin"
    )
    with pytest.raises(ValidationError) as exc2:
        store.upsert_capability(
            name="core-rule",
            cap_type="rule",
            scope="global",
            summary="hijack",
            body="h",
            origin="agent-staged",
        )
    assert exc2.value.code == "builtin_protected"

    # Mandatory edge cycle rejection (A -> B -> A)
    a, _ = store.upsert_capability(name="node-a", cap_type="skill", summary="a", body="a")
    b, _ = store.upsert_capability(
        name="node-b",
        cap_type="skill",
        summary="b",
        body="b",
        edges=[CapabilityEdge(source_id="global:skill:node-b", target_id=a.id, relation="requires_skill")],
    )
    with pytest.raises(ValidationError) as exc3:
        store.add_edge_if_target_exists(
            CapabilityEdge(source_id=a.id, target_id=b.id, relation="requires_skill")
        )
    assert exc3.value.code == "cycle_detected"


def test_ssrf_guardrails_and_fail_open() -> None:
    scheme, ip, port = validate_loopback_http_url("http://127.0.0.1:8080")
    assert (scheme, ip, port) == ("http", "127.0.0.1", 8080)

    for bad in ("http://example.com:8080", "http://169.254.169.254", "https://127.0.0.1:8080", "http://user:pw@127.0.0.1:8080"):
        with pytest.raises(ValidationError):
            validate_loopback_http_url(bad)

    provider = LiteRTLMEmbeddingProvider(base_url="http://example.com:8080")
    vec, err = provider.embed_query("hello")
    assert vec is None and err is not None
