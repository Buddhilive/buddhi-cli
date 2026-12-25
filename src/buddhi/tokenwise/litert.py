"""Single-instance LiteRT-LM OpenAI-compatible server probe and launcher.

Checks `GET /v1/models` on the configured loopback URL (default `http://127.0.0.1:9379`).
If unreachable, acquires a non-blocking cross-process lockfile, re-checks availability
and a spawn cooldown, spawns one detached `litert-lm serve` process, and returns
immediately so hooks never block or spawn duplicate servers.
"""

from __future__ import annotations

import ipaddress
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_DEFAULT_PROBE_TIMEOUT = 0.35
_DEFAULT_SPAWN_COOLDOWN_S = 30.0
_STALE_LOCK_S = 60.0


def _default_buddhi_home() -> Path:
    raw = os.environ.get("BUDDHI_HOME", "").strip()
    return (Path(raw).expanduser() if raw else Path.home() / ".buddhi").resolve()


def _parse_loopback_host_port(base_url: str) -> tuple[str, int] | None:
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = parsed.hostname
    if not host:
        return None
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if host.lower() == "localhost":
        return "127.0.0.1", port
    try:
        if ipaddress.ip_address(host).is_loopback:
            return host, port
    except ValueError:
        return None
    return None


def probe_litert_models(
    base_url: str,
    *,
    timeout: float = _DEFAULT_PROBE_TIMEOUT,
) -> list[str] | None:
    """Probe `GET {base_url}/v1/models` without proxies.

    Returns the list of model IDs if the server responds with HTTP 2xx, else None.
    """
    url = f"{base_url.rstrip('/')}/v1/models"
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=max(0.1, timeout)) as resp:
            status = int(getattr(resp, "status", 200))
            if not (200 <= status < 300):
                return None
            raw = resp.read(64 * 1024).decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError, TimeoutError):
        return None

    try:
        data = json.loads(raw)
        items = data.get("data") if isinstance(data, dict) else None
        if isinstance(items, list):
            return [
                str(item["id"]).strip()
                for item in items
                if isinstance(item, dict) and item.get("id")
            ]
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def select_model(available_models: list[str], preferred: str) -> str:
    """Return preferred model if served, else first Gemma model, else first available."""
    if not available_models:
        return preferred
    pref_low = preferred.strip().lower()
    for mid in available_models:
        if mid.lower() == pref_low:
            return mid
    for mid in available_models:
        if "gemma" in mid.lower():
            return mid
    return available_models[0]


def _try_acquire_lock(lock_path: Path, *, stale_after_s: float = _STALE_LOCK_S) -> bool:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, str(os.getpid()).encode("ascii", errors="ignore"))
            finally:
                os.close(fd)
            return True
        except FileExistsError:
            try:
                age = time.time() - lock_path.stat().st_mtime
                if age > stale_after_s:
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                return False
            return False
        except OSError:
            return False
    return False


def _release_lock(lock_path: Path) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except OSError:
        pass


def _recent_spawn_active(pid_path: Path, *, cooldown_s: float) -> bool:
    if not pid_path.is_file():
        return False
    try:
        data = json.loads(pid_path.read_text(encoding="utf-8"))
        started_at = float(data.get("started_at") or 0.0)
        if (time.time() - started_at) < cooldown_s:
            return True
    except (OSError, ValueError, TypeError):
        return False
    return False


def _spawn_detached_server(
    cli_path: str,
    *,
    host: str,
    port: int,
    buddhi_home: Path,
) -> int:
    log_dir = buddhi_home / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "litert-lm.log"
    cmd = [cli_path, "serve", "--host", host, "--port", str(port)]
    with log_path.open("ab") as log_fh:
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=log_fh,
                close_fds=True,
                creationflags=creationflags,
            )
        else:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=log_fh,
                close_fds=True,
                start_new_session=True,
            )
    return int(proc.pid)


def ensure_litert_server(
    base_url: str,
    preferred_model: str,
    *,
    auto_start: bool = True,
    buddhi_home: Path | None = None,
    probe_timeout: float = _DEFAULT_PROBE_TIMEOUT,
    spawn_cooldown_s: float = _DEFAULT_SPAWN_COOLDOWN_S,
) -> tuple[str | None, str | None]:
    """Ensure a single LiteRT-LM OpenAI server is reachable on `base_url`.

    Returns `(selected_model_id, None)` when ready, or `(None, reason)` when
    the caller should fall back to deterministic filtering.
    """
    models = probe_litert_models(base_url, timeout=probe_timeout)
    if models is not None:
        return select_model(models, preferred_model), None

    if not auto_start:
        return None, "server_unreachable"

    host_port = _parse_loopback_host_port(base_url)
    if host_port is None:
        return None, "server_unreachable"

    cli_path = shutil.which("litert-lm")
    if not cli_path:
        return None, "litert_cli_missing"

    home = (buddhi_home or _default_buddhi_home()).resolve()
    lock_path = home / "litert-lm.lock"
    pid_path = home / "litert-lm.pid"

    if not _try_acquire_lock(lock_path):
        return None, "server_starting"

    try:
        # Double-check after acquiring the lock to avoid duplicate spawns
        models = probe_litert_models(base_url, timeout=probe_timeout)
        if models is not None:
            return select_model(models, preferred_model), None

        if _recent_spawn_active(pid_path, cooldown_s=spawn_cooldown_s):
            return None, "server_starting"

        host, port = host_port
        pid = _spawn_detached_server(cli_path, host=host, port=port, buddhi_home=home)
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(
            json.dumps(
                {
                    "pid": pid,
                    "host": host,
                    "port": port,
                    "base_url": base_url.rstrip("/"),
                    "started_at": time.time(),
                }
            ),
            encoding="utf-8",
        )
        return None, "server_starting"
    except OSError:
        return None, "spawn_failed"
    finally:
        _release_lock(lock_path)
