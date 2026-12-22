"""Cross-platform user-scoped OS service installers (`buddhi service`)."""

from __future__ import annotations

import platform
import sys
from pathlib import Path
from typing import Any

from buddhi.config import BuddhiConfig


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
        "  <key>Label</key><string>ai.buddhi.daemon</string>\n"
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
        '<?xml version="1.0" encoding="UTF-16"?>\n'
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


class ServiceManager:
    def __init__(self, cfg: BuddhiConfig) -> None:
        self.cfg = cfg
        self.system = platform.system().lower()

    def manifest_path(self) -> Path:
        if "windows" in self.system:
            return self.cfg.home_dir / "BuddhiDaemon.xml"
        if "darwin" in self.system:
            return Path.home() / "Library" / "LaunchAgents" / "ai.buddhi.daemon.plist"
        return Path.home() / ".config" / "systemd" / "user" / "buddhi-daemon.service"

    def install(self) -> Path:
        self.cfg.ensure_dirs()
        path = self.manifest_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if "windows" in self.system:
            content = render_windows_task_xml(self.cfg)
        elif "darwin" in self.system:
            content = render_launchd_plist(self.cfg)
        else:
            content = render_systemd_unit(self.cfg)
        path.write_text(content, encoding="utf-8")
        return path

    def uninstall(self) -> bool:
        path = self.manifest_path()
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
