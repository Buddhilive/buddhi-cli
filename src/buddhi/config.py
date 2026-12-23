"""Configuration, runtime paths, loopback guards, and secret redaction."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import stat
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from buddhi import (
    DEFAULT_CONTEXT_BUDGET,
    DEFAULT_DAEMON_HOST,
    DEFAULT_DAEMON_PORT,
    DEFAULT_LITERT_HOST,
    DEFAULT_LITERT_PORT,
    DEFAULT_MODEL_FILE,
    DEFAULT_MODEL_REPO,
)

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_SECRET_PATTERNS = [
    re.compile(r"(buddhi\.session\.)[^\s,;\"']+"),
    re.compile(r"(Authorization:\s*Bearer\s+)[^\s,;\"']+", re.IGNORECASE),
    re.compile(r"(ticket=)[^\s&#\"']+"),
]


def redact_secrets(text: str) -> str:
    """Scrub session tokens, bearer tokens, and tickets from log strings."""
    result = text
    for pattern in _SECRET_PATTERNS:
        result = pattern.sub(r"\1[REDACTED]", result)
    return result


def validate_loopback_host(host: str) -> str:
    """Reject any non-loopback bind address (e.g., 0.0.0.0, ::, LAN IPs)."""
    candidate = host.strip().lower()
    if candidate in _LOOPBACK_HOSTS:
        return candidate
    try:
        ip = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError(f"Non-loopback host rejected: {host!r}") from exc
    if not ip.is_loopback:
        raise ValueError(f"Non-loopback host rejected: {host!r}")
    return str(ip)


def get_buddhi_home() -> Path:
    """Resolve ~/.buddhi (honoring BUDDHI_HOME override for isolation)."""
    override = os.environ.get("BUDDHI_HOME")
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".buddhi").resolve()


def get_agents_home() -> Path:
    """Resolve ~/.agents user-global directory."""
    return (Path.home() / ".agents").resolve()


class BuddhiConfig(BaseModel):
    """Persistent user/runtime configuration for Buddhi."""

    daemon_host: str = DEFAULT_DAEMON_HOST
    daemon_port: int = Field(default=DEFAULT_DAEMON_PORT, ge=0, le=65535)
    litert_host: str = DEFAULT_LITERT_HOST
    litert_port: int = Field(default=DEFAULT_LITERT_PORT, ge=0, le=65535)
    default_model_repo: str = DEFAULT_MODEL_REPO
    default_model_file: str = DEFAULT_MODEL_FILE
    default_model_id: str | None = None
    litert_backend: Literal["gpu", "cpu", "auto"] = "gpu"
    fallback_to_cpu: bool = True
    speculative_decoding: bool = False
    context_budget: int = Field(default=DEFAULT_CONTEXT_BUDGET, ge=512)
    ws_max_clients: int = Field(default=32, ge=1)
    ws_heartbeat_interval_s: float = Field(default=30.0, gt=0)
    ws_pong_timeout_s: float = Field(default=2.0, gt=0)
    ws_outbox_max_frames: int = Field(default=1024, ge=1)
    ws_outbox_max_bytes: int = Field(default=8 * 1024 * 1024, ge=1024)
    ws_inbox_max_frames: int = Field(default=32, ge=1)
    ws_inbox_max_bytes: int = Field(default=4 * 1024 * 1024, ge=1024)
    normal_pool_size: int = Field(default=8, ge=1)
    slow_pool_size: int = Field(default=4, ge=1)
    theme: Literal["light", "dark", "system"] = "dark"
    capability_subgraph_mode: bool = False
    capability_token_budget: int = Field(default=1500, ge=256)

    @field_validator("daemon_host", "litert_host")
    @classmethod
    def _check_loopback(cls, value: str) -> str:
        return validate_loopback_host(value)

    @property
    def home_dir(self) -> Path:
        return get_buddhi_home()

    @property
    def db_path(self) -> Path:
        return self.home_dir / "buddhi.db"

    @property
    def config_path(self) -> Path:
        return self.home_dir / "config.toml"

    @property
    def litert_config_path(self) -> Path:
        return self.home_dir / "litert-lm-config.json"

    @property
    def daemon_state_path(self) -> Path:
        return self.home_dir / "daemon.state.json"

    @property
    def runtime_state_path(self) -> Path:
        return self.home_dir / "runtime.json"

    @property
    def artifacts_dir(self) -> Path:
        return self.home_dir / "artifacts"

    @property
    def backups_dir(self) -> Path:
        return self.home_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.home_dir / "logs"

    @property
    def litert_log_path(self) -> Path:
        return self.logs_dir / "litert.log"

    @property
    def resolved_model_id(self) -> str:
        """Return explicit default_model_id or filename stem without .litertlm."""
        if self.default_model_id:
            return self.default_model_id
        return self.default_model_file.removesuffix(".litertlm")

    def ensure_dirs(self) -> None:
        for path in (self.home_dir, self.artifacts_dir, self.backups_dir, self.logs_dir):
            path.mkdir(parents=True, exist_ok=True)


def load_config(config_path: Path | None = None) -> BuddhiConfig:
    """Load config from ~/.buddhi/config.toml if present, otherwise defaults."""
    path = config_path or (get_buddhi_home() / "config.toml")
    if not path.exists():
        return BuddhiConfig()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return BuddhiConfig.model_validate(data)


def write_default_config(config: BuddhiConfig | None = None) -> Path:
    """Create ~/.buddhi/config.toml with defaults if missing."""
    cfg = config or BuddhiConfig()
    cfg.ensure_dirs()
    path = cfg.config_path
    if not path.exists():
        content = (
            f'daemon_host = "{cfg.daemon_host}"\n'
            f"daemon_port = {cfg.daemon_port}\n"
            f'litert_host = "{cfg.litert_host}"\n'
            f"litert_port = {cfg.litert_port}\n"
            f'default_model_repo = "{cfg.default_model_repo}"\n'
            f'default_model_file = "{cfg.default_model_file}"\n'
            f'litert_backend = "{cfg.litert_backend}"\n'
            f"fallback_to_cpu = {str(cfg.fallback_to_cpu).lower()}\n"
            f"speculative_decoding = {str(cfg.speculative_decoding).lower()}\n"
            f"context_budget = {cfg.context_budget}\n"
            f'theme = "{cfg.theme}"\n'
            f"capability_subgraph_mode = {str(cfg.capability_subgraph_mode).lower()}\n"
            f"capability_token_budget = {cfg.capability_token_budget}\n"
        )
        path.write_text(content, encoding="utf-8")
    return path


def _set_private_permissions(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    elif os.name == "nt":
        import getpass
        import subprocess

        user = os.environ.get("USERNAME") or getpass.getuser()
        if user:
            try:
                subprocess.run(
                    ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(R,W)"],
                    capture_output=True,
                    check=False,
                    timeout=5.0,
                )
            except OSError:
                pass


def write_daemon_state(path: Path, payload: dict[str, Any]) -> None:
    """Persist daemon PID, host, port, and local token with restrictive permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    _set_private_permissions(tmp)
    tmp.replace(path)
    _set_private_permissions(path)


def read_daemon_state(path: Path | None = None) -> dict[str, Any] | None:
    """Load daemon state JSON if present and valid."""
    target = path or (get_buddhi_home() / "daemon.state.json")
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None
