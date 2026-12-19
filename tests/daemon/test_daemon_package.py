"""Smoke test confirming `buddhi.daemon` and `buddhi.tui` import without optional extras."""

import buddhi.daemon
import buddhi.tui


def test_daemon_and_tui_packages_import() -> None:
    assert buddhi.daemon.__doc__ is not None
    assert buddhi.tui.__doc__ is not None
