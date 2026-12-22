"""Tests for loopback Host/Origin checks, one-time #ticket= auth, and WS subprotocol."""

from __future__ import annotations

from buddhi.app_server.auth import (
    WS_PROTOCOL_RPC,
    WS_PROTOCOL_SESSION_PREFIX,
    AuthManager,
)


def test_one_time_ticket_and_origin_binding() -> None:
    auth = AuthManager(port=7420, ticket_ttl_s=10.0)
    ticket = auth.issue_ticket()
    token = auth.exchange_ticket(ticket, origin="http://127.0.0.1:7420")
    assert token is not None
    # Ticket cannot be reused
    assert auth.exchange_ticket(ticket, origin="http://127.0.0.1:7420") is None
    # Origin-bound check
    assert auth.verify_bearer(token, origin="http://127.0.0.1:7420") is True
    assert auth.verify_bearer(token, origin="https://evil.example") is False
    # WS subprotocol auth echoes buddhi.rpc only
    ok, selected = auth.verify_ws_subprotocols(
        [WS_PROTOCOL_RPC, f"{WS_PROTOCOL_SESSION_PREFIX}{token}"],
        origin="http://127.0.0.1:7420",
    )
    assert ok is True
    assert selected == WS_PROTOCOL_RPC
    # Revocation invalidates session
    assert auth.revoke_session(token) is True
    assert auth.verify_bearer(token, origin="http://127.0.0.1:7420") is False


def test_host_and_origin_allowlist() -> None:
    auth = AuthManager(port=7420)
    assert auth.is_valid_host("127.0.0.1:7420") is True
    assert auth.is_valid_host("evil.rebind.example:7420") is False
    assert auth.is_valid_origin("http://127.0.0.1:7420") is True
    assert auth.is_valid_origin("http://tauri.localhost") is True
    assert auth.is_valid_origin("https://attacker.example") is False
