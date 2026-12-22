"""Textual light and dark themes synced to `DESIGN.md` sRGB hex tokens."""

from __future__ import annotations

from textual.theme import Theme

BUDDHI_DARK = Theme(
    name="buddhi-dark",
    primary="#e05d38",
    secondary="#2a3656",
    accent="#e05d38",
    foreground="#e5e5e5",
    background="#1c2433",
    surface="#2a3040",
    panel="#2a303f",
    warning="#f28d6a",
    error="#c92a2a",
    success="#4ade80",
    dark=True,
)

BUDDHI_LIGHT = Theme(
    name="buddhi-light",
    primary="#e05d38",
    secondary="#d6e4f0",
    accent="#b13918",
    foreground="#333333",
    background="#e8ebed",
    surface="#ffffff",
    panel="#dddfe2",
    warning="#b13918",
    error="#c92a2a",
    success="#15803d",
    dark=False,
)
