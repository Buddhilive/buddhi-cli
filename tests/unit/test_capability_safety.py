"""Unit tests for ingestion safety caps, symlink/dotfile guards, MCP config, and env filtering."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from buddhi.agents_loader.mcp_config import load_mcp_config
from buddhi.capabilities.safety import (
    MAX_CAPABILITY_BYTES,
    MAX_CAPABILITY_FILES,
    CapabilitySafetyError,
    validate_capability_safety,
    validate_frontmatter_size,
    validate_tool_arguments,
)
from buddhi.core.tools.mcp_bridge import _sanitized_env


def test_safety_rejects_oversized_content_and_file_count() -> None:
    with pytest.raises(CapabilitySafetyError, match="16 MiB"):
        validate_capability_safety(content_bytes=MAX_CAPABILITY_BYTES + 1)

    with pytest.raises(CapabilitySafetyError, match="512"):
        validate_capability_safety(
            attachments=[f"file_{i}.md" for i in range(MAX_CAPABILITY_FILES + 1)]
        )

    with pytest.raises(CapabilitySafetyError, match="64 KiB|65536"):
        validate_frontmatter_size("a: " + ("x" * 70_000))


def test_safety_rejects_traversal_and_dotfiles(tmp_path: Path) -> None:
    with pytest.raises(CapabilitySafetyError, match="traversal"):
        validate_capability_safety(attachments=["../secret.txt"])
    with pytest.raises(CapabilitySafetyError, match="Hidden|dotfile"):
        validate_capability_safety(attachments=[".env"])
    with pytest.raises(CapabilitySafetyError, match="Absolute"):
        validate_capability_safety(attachments=["/etc/passwd"])

    skill_dir = tmp_path / ".agents" / "skills" / "demo"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# Demo", encoding="utf-8")
    (skill_dir / ".secret").write_text("hidden", encoding="utf-8")
    warnings = validate_capability_safety(asset_path=skill_dir, asset_root=tmp_path)
    assert any(".secret" in w for w in warnings)


def test_safety_rejects_external_symlink_if_supported(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("secret", encoding="utf-8")
    link = root / "link.md"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink privilege unavailable on this OS")
    with pytest.raises(CapabilitySafetyError, match="Symlink"):
        validate_capability_safety(asset_path=link, asset_root=root)


def test_load_mcp_config_rejects_remote_transports(tmp_path: Path) -> None:
    cfg = tmp_path / "mcp_config.json"
    cfg.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "remote_url": {"url": "https://example.com/mcp"},
                    "remote_oauth": {"command": "node", "oauth": {"clientId": "x"}},
                    "remote_sse": {"command": "node", "transport": "sse"},
                    "remote_ep": {"endpoint": "https://example.com"},
                    "local_ok": {"command": "python", "args": ["-V"]},
                }
            }
        ),
        encoding="utf-8",
    )
    servers, warnings = load_mcp_config(cfg, "project")
    assert list(servers.keys()) == ["local_ok"]
    assert len(warnings) == 4


def test_sanitized_env_allowlist_and_extra_denylist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "super-secret")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")
    monkeypatch.setenv("BUDDHI_LOCAL_TOKEN", "bud_secret")
    env = _sanitized_env(
        {
            "SAFE_CUSTOM": "ok",
            "LD_PRELOAD": "/tmp/evil.so",
            "PYTHONPATH": "/tmp/evil",
            "BUDDHI_INJECTED": "nope",
            "HTTP_PROXY": "http://evil:8080",
        }
    )
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert "GITHUB_TOKEN" not in env
    assert "BUDDHI_LOCAL_TOKEN" not in env
    assert "LD_PRELOAD" not in env
    assert "PYTHONPATH" not in env
    assert "BUDDHI_INJECTED" not in env
    assert "HTTP_PROXY" not in env
    assert env["SAFE_CUSTOM"] == "ok"
    assert env["HF_HUB_OFFLINE"] == "1"


def test_validate_tool_arguments() -> None:
    schema = {
        "type": "object",
        "properties": {"name": {"type": "string"}, "count": {"type": "integer"}},
        "required": ["name"],
        "additionalProperties": False,
    }
    assert validate_tool_arguments({"name": "ok", "count": 2}, schema) == []
    assert validate_tool_arguments({"count": 2}, schema)
    assert validate_tool_arguments({"name": 123}, schema)
    assert validate_tool_arguments({"name": "ok", "extra": True}, schema)
    assert validate_tool_arguments({"name": "x" * (1024 * 1024 + 10)}, schema)
