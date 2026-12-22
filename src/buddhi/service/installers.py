"""Cross-platform user-scoped OS service installers (`buddhi service`)."""

from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path
from typing import Any

from buddhi.config import BuddhiConfig

WINDOWS_TASK_NAME = "BuddhiDaemon"
LAUNCHD_LABEL = "ai.buddhi.daemon"
SYSTEMD_UNIT_NAME = "buddhi-daemon.service"


def render_systemd_unit(cfg: BuddhiConfig) -> str:
    exec_cmd = f"{sys.executable} -m buddhi serve --host {cfg.daemon_host} --port {cfg.daemon_port}"
    return (
        "[Unit]\n"
        "Description=Buddhi Local Agentic Daemon\n"
        "After=network.target\n\n"
        "[Service]\n"
        "Type=simple\n"
        f"ExecStart={exec_cmd}\n"
        "Restart=on-failure\n"
        "RestartSec=3\n"
        f"StandardOutput=append:{cfg.logs_dir / 'daemon.log'}\n"
        f"StandardError=append:{cfg.logs_dir / 'daemon.log'}\n\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def render_launchd_plist(cfg: BuddhiConfig) -> str:
    log_path = cfg.logs_dir / "daemon.log"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0"><dict>\n'
        f"  <key>Label</key><string>{LAUNCHD_LABEL}</string>\n"
        "  <key>ProgramArguments</key><array>\n"
        f"    <string>{sys.executable}</string>\n"
        "    <string>-m</string><string>buddhi</string>\n"
        "    <string>serve</string>\n"
        f"    <string>--host</string><string>{cfg.daemon_host}</string>\n"
        f"    <string>--port</string><string>{cfg.daemon_port}</string>\n"
        "  </array>\n"
        "  <key>RunAtLoad</key><true/>\n"
        "  <key>KeepAlive</key><true/>\n"
        f"  <key>StandardOutPath</key><string>{log_path}</string>\n"
        f"  <key>StandardErrorPath</key><string>{log_path}</string>\n"
        "</dict></plist>\n"
    )


def render_windows_task_xml(cfg: BuddhiConfig) -> str:
    args = f"-m buddhi serve --host {cfg.daemon_host} --port {cfg.daemon_port}"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        "  <Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers>\n"
        "  <Settings><RestartOnFailure>"
        "<Interval>PT1M</Interval><Count>3</Count>"
        "</RestartOnFailure></Settings>\n"
        "  <Actions><Exec>\n"
        f"    <Command>{sys.executable}</Command>\n"
        f"    <Arguments>{args}</Arguments>\n"
        "  </Exec></Actions>\n"
        "</Task>\n"
    )


def _run_service_cmd(args: list[str]) -> dict[str, Any]:
    try:
        proc = subprocess.run(args, capture_output=True, text=True, check=False, timeout=15.0)
        return {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
        }
    except OSError as exc:
        return {"ok": False, "returncode": -1, "stdout": "", "stderr": str(exc)}


class ServiceManager:
    def __init__(self, cfg: BuddhiConfig) -> None:
        self.cfg = cfg
        self.system = platform.system().lower()

    def manifest_path(self) -> Path:
        if "windows" in self.system:
            return self.cfg.home_dir / f"{WINDOWS_TASK_NAME}.xml"
        if "darwin" in self.system:
            return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"
        return Path.home() / ".config" / "systemd" / "user" / SYSTEMD_UNIT_NAME

    def install(self, *, register: bool = True) -> Path:
        self.cfg.ensure_dirs()
        path = self.manifest_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if "windows" in self.system:
            content = render_windows_task_xml(self.cfg)
            path.write_text(content, encoding="utf-8")
            if register:
                _run_service_cmd(
                    ["schtasks", "/Create", "/TN", WINDOWS_TASK_NAME, "/XML", str(path), "/F"]
                )
        elif "darwin" in self.system:
            content = render_launchd_plist(self.cfg)
            path.write_text(content, encoding="utf-8")
            if register:
                _run_service_cmd(["launchctl", "load", "-w", str(path)])
        else:
            content = render_systemd_unit(self.cfg)
            path.write_text(content, encoding="utf-8")
            if register:
                _run_service_cmd(["systemctl", "--user", "daemon-reload"])
                _run_service_cmd(["systemctl", "--user", "enable", "--now", SYSTEMD_UNIT_NAME])
        return path

    def start(self) -> dict[str, Any]:
        path = self.manifest_path()
        if "windows" in self.system:
            return _run_service_cmd(["schtasks", "/Run", "/TN", WINDOWS_TASK_NAME])
        if "darwin" in self.system:
            return _run_service_cmd(["launchctl", "load", "-w", str(path)])
        return _run_service_cmd(["systemctl", "--user", "start", SYSTEMD_UNIT_NAME])

    def stop(self) -> dict[str, Any]:
        path = self.manifest_path()
        if "windows" in self.system:
            return _run_service_cmd(["schtasks", "/End", "/TN", WINDOWS_TASK_NAME])
        if "darwin" in self.system:
            return _run_service_cmd(["launchctl", "unload", str(path)])
        return _run_service_cmd(["systemctl", "--user", "stop", SYSTEMD_UNIT_NAME])

    def uninstall(self, *, unregister: bool = True) -> bool:
        path = self.manifest_path()
        if unregister:
            if "windows" in self.system:
                _run_service_cmd(["schtasks", "/Delete", "/TN", WINDOWS_TASK_NAME, "/F"])
            elif "darwin" in self.system:
                _run_service_cmd(["launchctl", "unload", str(path)])
            else:
                _run_service_cmd(["systemctl", "--user", "disable", "--now", SYSTEMD_UNIT_NAME])
        if path.exists():
            path.unlink()
            return True
        return False

    def status(self) -> dict[str, Any]:
        path = self.manifest_path()
        return {
            "platform": self.system,
            "manifest_path": str(path),
            "installed": path.exists(),
            "daemon_url": f"http://{self.cfg.daemon_host}:{self.cfg.daemon_port}",
        }


def get_service_manager(cfg: BuddhiConfig) -> ServiceManager:
    return ServiceManager(cfg)
