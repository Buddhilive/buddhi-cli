"""Generate src/buddhi/assets/catalog/legacy_manifest.json from git tags and legacy hashes."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LEGACY_SDD_PATH = REPO_ROOT / "src" / "buddhi" / "assets" / "catalog" / "legacy_sdd_hashes.json"
OUT_PATH = REPO_ROOT / "src" / "buddhi" / "assets" / "catalog" / "legacy_manifest.json"

EXCLUDED_REL_PREFIXES = (
    ".agents/skills/a11y/",
    ".agent/skills/a11y/",
)
EXCLUDED_REL_PATHS = frozenset(
    {
        ".agents/.gitignore",
        ".agents/hooks.json",
        ".agents/hooks/graph_context.py",
        ".agents/mcp_config.json",
        ".agents/rules/buddhi.md",
        ".agent/.gitignore",
        ".agent/hooks.json",
        ".agent/hooks/graph_context.py",
        ".agent/mcp_config.json",
        ".agent/rules/buddhi.md",
    }
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _should_skip(rel_posix: str) -> bool:
    if rel_posix in EXCLUDED_REL_PATHS:
        return True
    return any(rel_posix.startswith(p) for p in EXCLUDED_REL_PREFIXES)


def _collect_from_legacy_sdd(entries: dict[str, set[str]]) -> None:
    if not LEGACY_SDD_PATH.is_file():
        return
    data = json.loads(LEGACY_SDD_PATH.read_text(encoding="utf-8"))
    for skill, hashes in (data.get("skills") or {}).items():
        for prefix in (".agent", ".agents"):
            key = f"{prefix}/skills/{skill}/SKILL.md"
            for h in hashes:
                entries[key].add(h)
    for tpl, hashes in (data.get("templates") or {}).items():
        for prefix in (".agent", ".agents"):
            key = f"{prefix}/templates/{tpl}"
            for h in hashes:
                entries[key].add(h)


def _collect_from_tag(tag: str, entries: dict[str, set[str]]) -> None:
    try:
        out = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", tag],
            cwd=REPO_ROOT,
            text=True,
        )
    except subprocess.CalledProcessError:
        return
    for raw_path in out.splitlines():
        target_rel: str | None = None
        if raw_path.startswith((".agents/", ".agent/")):
            target_rel = raw_path
        elif raw_path.startswith("src/buddhi/assets/bootstrap/"):
            sub = raw_path[len("src/buddhi/assets/bootstrap/") :]
            target_rel = f".agents/{sub}"
        if not target_rel or _should_skip(target_rel):
            continue
        blob = subprocess.check_output(["git", "show", f"{tag}:{raw_path}"], cwd=REPO_ROOT)
        entries[target_rel].add(_sha256_bytes(blob))


def _collect_from_worktree(entries: dict[str, set[str]]) -> None:
    for base, prefix in (
        (REPO_ROOT / ".agents", ".agents"),
        (REPO_ROOT / "src" / "buddhi" / "assets" / "bootstrap", ".agents"),
    ):
        if not base.is_dir():
            continue
        for f in base.rglob("*"):
            if not f.is_file():
                continue
            rel = f"{prefix}/{f.relative_to(base).as_posix()}"
            if _should_skip(rel):
                continue
            entries[rel].add(_sha256_bytes(f.read_bytes()))


def main() -> None:
    entries: dict[str, set[str]] = defaultdict(set)
    _collect_from_legacy_sdd(entries)
    for tag in ("v1.0.0", "v1.1.0", "v2.0.0"):
        _collect_from_tag(tag, entries)
    _collect_from_worktree(entries)

    manifest = {
        "schema_version": 3,
        "whitelist": [".agents/skills/a11y/**"],
        "files": {k: sorted(v) for k, v in sorted(entries.items())},
    }
    OUT_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} with {len(manifest['files'])} legacy paths.")


if __name__ == "__main__":
    main()
