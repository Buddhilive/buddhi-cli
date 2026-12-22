"""Unit tests for OS service manifest generation."""

from __future__ import annotations

from buddhi.config import BuddhiConfig
from buddhi.service.installers import (
    render_launchd_plist,
    render_systemd_unit,
    render_windows_task_xml,
)


def test_service_manifests_bind_loopback_only() -> None:
    cfg = BuddhiConfig()
    systemd = render_systemd_unit(cfg)
    assert "--host 127.0.0.1 --port 7420" in systemd
    plist = render_launchd_plist(cfg)
    assert "ai.buddhi.daemon" in plist
    assert "127.0.0.1" in plist
    xml = render_windows_task_xml(cfg)
    assert "--host 127.0.0.1 --port 7420" in xml
