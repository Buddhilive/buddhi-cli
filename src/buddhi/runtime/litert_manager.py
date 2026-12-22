"""Isolated LiteRT-LM CLI subprocess manager and model lifecycle wrapper."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx

from buddhi.config import BuddhiConfig


class LiteRTNotFoundError(RuntimeError):
    """Raised when the `litert-lm` CLI binary is not available."""


class LiteRTStartupError(RuntimeError):
    """Raised when `litert-lm serve` fails to reach readiness."""


class LiteRTManager:
    """Manages isolated `~/.buddhi/litert-lm-config.json` and `litert-lm serve` lifecycle."""

    def __init__(self, config: BuddhiConfig) -> None:
        self.config = config
        self._process: subprocess.Popen[str] | None = None
        self.active_backend: str = config.litert_backend
        self.base_url = f"http://{config.litert_host}:{config.litert_port}"

    def resolve_binary(self) -> str:
        override = os.environ.get("BUDDHI_LITERT_LM_BIN")
        if override and Path(override).exists():
            return override
        found = shutil.which("litert-lm")
        if found:
            return found
        local_bin = (
            Path.home() / ".local" / "bin" / ("litert-lm.exe" if os.name == "nt" else "litert-lm")
        )
        if local_bin.exists():
            return str(local_bin)
        raise LiteRTNotFoundError(
            "LiteRT-LM CLI (`litert-lm`) not found. Install it with: uv tool install litert-lm"
        )

    def write_config(self, backend: str | None = None) -> Path:
        """Render an isolated Buddhi-owned config without touching ~/.litert-lm/config.json."""
        self.config.ensure_dirs()
        chosen_backend = backend or self.config.litert_backend
        if chosen_backend == "auto":
            chosen_backend = "gpu"
        payload = {
            "backend": chosen_backend,
            "enable_speculative_decoding": self.config.speculative_decoding,
            "default_model_repo": self.config.default_model_repo,
            "default_model_file": self.config.default_model_file,
            "host": self.config.litert_host,
            "port": self.config.litert_port,
        }
        target = self.config.litert_config_path
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self.active_backend = chosen_backend
        return target

    def is_healthy(self, timeout_s: float = 1.5) -> bool:
        try:
            resp = httpx.get(f"{self.base_url}/v1/models", timeout=timeout_s)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def start(self, startup_timeout_s: float = 45.0) -> dict[str, Any]:
        """Attach to an existing healthy LiteRT-LM server or spawn a managed instance."""
        if self.is_healthy():
            return {
                "status": "ready",
                "mode": "attached",
                "base_url": self.base_url,
                "backend": self.active_backend,
            }

        binary = self.resolve_binary()
        warnings: list[str] = []
        backends_to_try = [
            self.config.litert_backend if self.config.litert_backend != "auto" else "gpu"
        ]
        if backends_to_try[0] == "gpu" and self.config.fallback_to_cpu:
            backends_to_try.append("cpu")

        for idx, backend in enumerate(backends_to_try):
            config_path = self.write_config(backend=backend)
            cmd = [
                binary,
                "serve",
                "--config",
                str(config_path),
                "--host",
                self.config.litert_host,
                "--port",
                str(self.config.litert_port),
            ]
            kwargs: dict[str, Any] = {
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "text": True,
            }
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                kwargs["start_new_session"] = True
            self._process = subprocess.Popen(cmd, **kwargs)
            self._record_runtime_state(self._process.pid, backend)

            deadline = time.monotonic() + startup_timeout_s
            while time.monotonic() < deadline:
                if self._process.poll() is not None:
                    break
                if self.is_healthy(timeout_s=1.0):
                    return {
                        "status": "ready",
                        "mode": "managed",
                        "pid": self._process.pid,
                        "base_url": self.base_url,
                        "backend": backend,
                        "warnings": warnings,
                    }
                time.sleep(0.25)

            self.stop()
            if idx == 0 and backend == "gpu" and self.config.fallback_to_cpu:
                warnings.append("LITERT_GPU_FALLBACK: GPU backend failed; falling back to CPU.")

        raise LiteRTStartupError(
            f"litert-lm serve failed to become healthy on {self.base_url} "
            f"within {startup_timeout_s}s"
        )

    def stop(self) -> None:
        proc = self._process
        self._process = None
        if proc is None or proc.poll() is not None:
            return
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                try:
                    proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
        if self.config.runtime_state_path.exists():
            self.config.runtime_state_path.unlink(missing_ok=True)

    def run_cli(self, *args: str, timeout_s: float = 120.0) -> subprocess.CompletedProcess[str]:
        binary = self.resolve_binary()
        return subprocess.run(
            [binary, *args],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )

    def list_models(self) -> list[dict[str, Any]]:
        if self.is_healthy():
            try:
                resp = httpx.get(f"{self.base_url}/v1/models", timeout=3.0)
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    if isinstance(data, list):
                        return data
            except httpx.HTTPError:
                pass
        return [
            {
                "id": self.config.default_model_file.removesuffix(".litertlm"),
                "repo": self.config.default_model_repo,
                "filename": self.config.default_model_file,
                "backend": self.active_backend,
                "default": True,
            }
        ]

    def _record_runtime_state(self, pid: int, backend: str) -> None:
        self.config.ensure_dirs()
        self.config.runtime_state_path.write_text(
            json.dumps(
                {
                    "pid": pid,
                    "host": self.config.litert_host,
                    "port": self.config.litert_port,
                    "backend": backend,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
