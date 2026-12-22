"""Static hygiene and Tauri CSP contract tests (SC-002, FR-001, FR-019, FR-020)."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCAN_DIRS = [ROOT / "src", ROOT / "web-ui" / "src", ROOT / "desktop" / "src-tauri" / "src"]
FORBIDDEN_PATTERNS = [
    re.compile(r"\bdeepcode\b", re.IGNORECASE),
    re.compile(r"~/\.deepcode"),
    re.compile(r"temp[/\\]deepcode"),
]
TEXT_SUFFIXES = {".py", ".ts", ".html", ".css", ".tcss", ".rs", ".json", ".toml", ".sql", ".md"}


def test_no_deepcode_references_in_runtime_sources() -> None:
    violations: list[str] = []
    for base in SCAN_DIRS:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pattern in FORBIDDEN_PATTERNS:
                for match in pattern.finditer(text):
                    line_no = text.count("\n", 0, match.start()) + 1
                    violations.append(f"{path.relative_to(ROOT)}:{line_no}: {match.group(0)}")
    assert not violations, "Forbidden deepcode references found:\n" + "\n".join(violations)


def test_tauri_config_build_from_source_and_csp() -> None:
    conf_path = ROOT / "desktop" / "src-tauri" / "tauri.conf.json"
    assert conf_path.exists(), "desktop/src-tauri/tauri.conf.json must exist"
    conf = json.loads(conf_path.read_text(encoding="utf-8"))

    build = conf.get("build", {})
    assert build.get("beforeBuildCommand") == "pnpm --dir ../web-ui run build"
    assert build.get("frontendDist") == "../../web-ui/dist/web-ui/browser"
    assert "externalBin" not in conf.get("bundle", {})

    app = conf.get("app", {})
    assert app.get("withGlobalTauri") is False
    csp = app.get("security", {}).get("csp", "")
    assert "http://127.0.0.1:7420" in csp
    assert "ws://127.0.0.1:7420" in csp
    assert "127.0.0.1:8080" not in csp
    assert "https://" not in csp
