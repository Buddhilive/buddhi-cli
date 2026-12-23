"""Unit tests for shared daemon lifecycle bootstrap (`ensure_daemon`)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from buddhi.config import BuddhiConfig
from buddhi.service.lifecycle import DaemonHandle, DaemonStartupError, ensure_daemon


def test_ensure_daemon_reuses_healthy_instance(isolated_env: dict[str, Path]) -> None:
    cfg = BuddhiConfig(daemon_port=17420)
    cfg.ensure_dirs()
    cfg.daemon_state_path.write_text(
        json.dumps({"pid": 4242, "host": "127.0.0.1", "port": 17420, "local_token": "tok-123"}),
        encoding="utf-8",
    )

    with (
        patch("buddhi.service.lifecycle.is_daemon_healthy", return_value=True),
        patch("buddhi.service.lifecycle.subprocess.Popen") as popen,
    ):
        handle = ensure_daemon(cfg, timeout_s=2.0)

    assert isinstance(handle, DaemonHandle)
    assert handle.mode == "attached"
    assert handle.token == "tok-123"
    assert handle.base_url == "http://127.0.0.1:17420"
    popen.assert_not_called()


def test_ensure_daemon_spawns_and_waits_for_health(isolated_env: dict[str, Path]) -> None:
    cfg = BuddhiConfig(daemon_port=17421)
    cfg.ensure_dirs()
    fake_proc = MagicMock(pid=9999)
    fake_proc.poll.return_value = None

    health_calls = [False, False, True]

    def fake_healthy(base_url: str, timeout_s: float = 0.8) -> bool:
        val = health_calls.pop(0) if health_calls else True
        if val:
            cfg.daemon_state_path.write_text(
                json.dumps(
                    {"pid": 9999, "host": "127.0.0.1", "port": 17421, "local_token": "tok-new"}
                ),
                encoding="utf-8",
            )
        return val

    with (
        patch("buddhi.service.lifecycle.is_daemon_healthy", side_effect=fake_healthy),
        patch("buddhi.service.lifecycle.subprocess.Popen", return_value=fake_proc) as popen,
        patch("buddhi.service.lifecycle.time.sleep", return_value=None),
    ):
        handle = ensure_daemon(cfg, timeout_s=5.0)

    assert handle.mode == "spawned"
    assert handle.pid == 9999
    assert handle.token == "tok-new"
    popen.assert_called_once()
    cmd = popen.call_args.args[0]
    assert "serve" in cmd
    assert "--port" in cmd
    assert "17421" in cmd


def test_ensure_daemon_timeout_raises_with_log_tail(isolated_env: dict[str, Path]) -> None:
    cfg = BuddhiConfig(daemon_port=17422)
    cfg.ensure_dirs()
    log_path = cfg.logs_dir / "daemon.log"
    log_path.write_text("boom: port busy\n", encoding="utf-8")

    fake_proc = MagicMock(pid=7777)
    fake_proc.poll.return_value = 1

    with (
        patch("buddhi.service.lifecycle.is_daemon_healthy", return_value=False),
        patch("buddhi.service.lifecycle.subprocess.Popen", return_value=fake_proc),
        pytest.raises(DaemonStartupError, match="boom: port busy"),
    ):
        ensure_daemon(cfg, timeout_s=1.0)
