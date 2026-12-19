"""Smoke test confirming `buddhi.core` imports without optional extras."""

import buddhi.core


def test_core_package_imports() -> None:
    assert buddhi.core.__doc__ is not None
