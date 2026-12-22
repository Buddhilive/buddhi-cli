"""Loopback Host/Origin guards, one-time ticket auth, and origin-scoped sessions."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass

WS_PROTOCOL_RPC = "buddhi.rpc"
WS_PROTOCOL_SESSION_PREFIX = "buddhi.session."


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass
class PendingTicket:
    ticket_hash: str
    created_at: float
    expires_at: float


@dataclass
class SessionRecord:
    token_hash: str
    origin: str
    client_type: str
    created_at: float
    expires_at: float
    last_seen: float
    revoked: bool = False


class AuthManager:
    """Manages Host/Origin allowlists, single-use #ticket= exchange, and WS sessions."""

    def __init__(
        self,
        port: int,
        *,
        ticket_ttl_s: float = 60.0,
        session_ttl_s: float = 12 * 3600.0,
        idle_ttl_s: float = 2 * 3600.0,
        max_pending_tickets: int = 16,
        allow_testserver: bool = False,
    ) -> None:
        self.port = port
        self.ticket_ttl_s = ticket_ttl_s
        self.session_ttl_s = session_ttl_s
        self.idle_ttl_s = idle_ttl_s
        self.max_pending_tickets = max_pending_tickets
        self.allow_testserver = allow_testserver
        self._tickets: dict[str, PendingTicket] = {}
        self._sessions: dict[str, SessionRecord] = {}
        self.local_token: str = secrets.token_urlsafe(32)
        self._local_token_hash: str = _sha256_hex(self.local_token)

    def allowed_hosts(self) -> set[str]:
        hosts = {
            f"127.0.0.1:{self.port}",
            f"localhost:{self.port}",
            f"[::1]:{self.port}",
        }
        if self.allow_testserver:
            hosts.add("testserver")
        return hosts

    def allowed_origins(self) -> set[str]:
        return {
            f"http://127.0.0.1:{self.port}",
            f"http://localhost:{self.port}",
            "http://tauri.localhost",
            "https://tauri.localhost",
            "tauri://localhost",
        }

    def is_valid_host(self, host_header: str | None) -> bool:
        if not host_header:
            return False
        return host_header.strip().lower() in self.allowed_hosts()

    def is_valid_origin(self, origin_header: str | None) -> bool:
        if origin_header is None:
            return True
        return origin_header.strip().lower() in self.allowed_origins()

    def issue_ticket(self) -> str:
        """Issue a single-use ticket (<=16 pending, short TTL)."""
        self._prune()
        if len(self._tickets) >= self.max_pending_tickets:
            oldest_key = min(self._tickets, key=lambda k: self._tickets[k].created_at)
            del self._tickets[oldest_key]
        raw = secrets.token_urlsafe(32)
        digest = _sha256_hex(raw)
        now = time.monotonic()
        self._tickets[digest] = PendingTicket(
            ticket_hash=digest,
            created_at=now,
            expires_at=now + self.ticket_ttl_s,
        )
        return raw

    def exchange_ticket(self, ticket: str, origin: str, client_type: str = "web") -> str | None:
        """Atomically consume a one-time ticket and mint an origin-bound session token."""
        self._prune()
        if not ticket:
            return None
        candidate_hash = _sha256_hex(ticket)
        matched_key: str | None = None
        for key in list(self._tickets):
            if hmac.compare_digest(key, candidate_hash):
                matched_key = key
                break
        if matched_key is None:
            return None
        record = self._tickets.pop(matched_key)
        now = time.monotonic()
        if now > record.expires_at:
            return None
        session_token = secrets.token_urlsafe(32)
        token_hash = _sha256_hex(session_token)
        self._sessions[token_hash] = SessionRecord(
            token_hash=token_hash,
            origin=origin.strip().lower(),
            client_type=client_type,
            created_at=now,
            expires_at=now + self.session_ttl_s,
            last_seen=now,
        )
        return session_token

    def verify_bearer(self, token: str | None, origin: str | None = None) -> bool:
        """Verify either the local daemon bearer token or an origin-bound session token."""
        if not token:
            return False
        self._prune()
        candidate_hash = _sha256_hex(token)
        if hmac.compare_digest(candidate_hash, self._local_token_hash):
            return True
        for key, session in self._sessions.items():
            if hmac.compare_digest(key, candidate_hash):
                if session.revoked:
                    return False
                if origin is not None and session.origin != origin.strip().lower():
                    return False
                session.last_seen = time.monotonic()
                return True
        return False

    def verify_ws_subprotocols(
        self,
        protocols: list[str],
        origin: str | None,
    ) -> tuple[bool, str | None]:
        """Validate `buddhi.rpc` + `buddhi.session.<token>` and echo only `buddhi.rpc`."""
        cleaned = [p.strip() for p in protocols if p.strip()]
        if WS_PROTOCOL_RPC not in cleaned:
            return False, None
        session_token: str | None = None
        for proto in cleaned:
            if proto.startswith(WS_PROTOCOL_SESSION_PREFIX):
                session_token = proto[len(WS_PROTOCOL_SESSION_PREFIX) :]
                break
        if session_token is None:
            return False, None
        if not self.verify_bearer(session_token, origin=origin):
            return False, None
        return True, WS_PROTOCOL_RPC

    def revoke_session(self, token: str) -> bool:
        candidate_hash = _sha256_hex(token)
        for key, session in self._sessions.items():
            if hmac.compare_digest(key, candidate_hash):
                session.revoked = True
                return True
        return False

    def _prune(self) -> None:
        now = time.monotonic()
        expired_tickets = [k for k, t in self._tickets.items() if now > t.expires_at]
        for k in expired_tickets:
            del self._tickets[k]
        expired_sessions = [
            k
            for k, s in self._sessions.items()
            if s.revoked or now > s.expires_at or (now - s.last_seen) > self.idle_ttl_s
        ]
        for k in expired_sessions:
            del self._sessions[k]
