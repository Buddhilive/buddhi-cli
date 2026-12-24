"""Safe legacy v1.1.0 `.agents/` scanner, importer, and migrator.

Guarantees:
- Never follows symlinks or Windows directory junctions.
- Case-folded legacy SDD purge list: deletes only when file hash matches bundled copy;
  modified legacy SDD files are preserved on disk with a warning.
- Parses YAML frontmatter strictly with `yaml.safe_load`.
- Commits all imported custom/modified capabilities to SQLite BEFORE deleting any file.
- Malformed files are warned and preserved untouched on disk.
- `--dry-run` performs zero filesystem or database mutations.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from buddhi.capabilities.catalog import legacy_sdd_hashes, stock_content_hashes
from buddhi.capabilities.store import CapabilityStore
from buddhi.core.config import LEGACY_SDD_SKILLS, LEGACY_SDD_TEMPLATES, MAX_BODY_BYTES
from buddhi.core.hashing import sha256_text
from buddhi.core.models import MigrationReport, StatePreconditions
from buddhi.core.paths import make_capability_id, repo_scope_for
from buddhi.core.security import ValidationError, validate_capability_name

PRESERVED_ROOT_ITEMS: frozenset[str] = frozenset(
    {".gitignore", "hooks.json", "hooks", "mcp_config.json", "memory"}
)
PRESERVED_RULE_FILES: frozenset[str] = frozenset({"buddhi-mcp.md"})
LEGACY_SDD_SKILLS_FOLDED: frozenset[str] = frozenset(s.casefold() for s in LEGACY_SDD_SKILLS)
LEGACY_SDD_TEMPLATES_FOLDED: frozenset[str] = frozenset(t.casefold() for t in LEGACY_SDD_TEMPLATES)

_MIME_BY_SUFFIX: dict[str, str] = {
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".yaml": "application/x-yaml",
    ".yml": "application/x-yaml",
}


def _is_link_or_junction(path: Path) -> bool:
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)
    if callable(is_junction):
        try:
            return bool(is_junction(path))
        except OSError:
            return False
    return False


def _parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    """Parse optional YAML frontmatter using `yaml.safe_load`. Raises ValueError if malformed."""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("unterminated YAML frontmatter")
    header = text[4:end]
    body = text[end + 5 :].lstrip("\n")
    loaded = yaml.safe_load(header)
    if loaded is None:
        return {}, body
    if not isinstance(loaded, dict):
        raise ValueError("YAML frontmatter must be a mapping")
    return loaded, body


def _first_summary_line(meta: dict[str, Any], body: str, fallback: str) -> str:
    desc = meta.get("description")
    if isinstance(desc, str) and desc.strip():
        return desc.strip().splitlines()[0][:240]
    for line in body.splitlines():
        stripped = line.strip().lstrip("#").strip()
        if stripped:
            return stripped[:240]
    return fallback


@dataclass(slots=True)
class _Candidate:
    cap_type: str
    name: str
    title: str
    summary: str
    body: str
    tags: list[str]
    metadata: dict[str, Any]
    preconditions: StatePreconditions
    resources: dict[str, tuple[str, bytes]]
    raw_hash: str
    delete_path: Path
    is_dir: bool


def _collect_skill_resources(skill_dir: Path, agents_root: Path) -> dict[str, tuple[str, bytes]]:
    resources: dict[str, tuple[str, bytes]] = {}
    for root, dirs, files in os.walk(skill_dir, followlinks=False):
        root_path = Path(root)
        dirs[:] = [d for d in dirs if not _is_link_or_junction(root_path / d)]
        for fname in sorted(files):
            fpath = root_path / fname
            if fpath.name.casefold() == "skill.md" and fpath.parent == skill_dir:
                continue
            if _is_link_or_junction(fpath):
                continue
            resolved = fpath.resolve()
            if not resolved.is_relative_to(agents_root):
                continue
            mime = _MIME_BY_SUFFIX.get(fpath.suffix.casefold(), "text/plain")
            rel = fpath.relative_to(skill_dir).as_posix()
            try:
                data = fpath.read_bytes()
            except OSError:
                continue
            if b"\x00" in data or len(resources) >= 20:
                continue
            resources[rel] = (mime, data)
    return resources


def migrate_legacy_agents(
    repo_root: Path,
    store: CapabilityStore | None,
    *,
    dry_run: bool = False,
    known_stock_hashes: set[str] | None = None,
) -> MigrationReport:
    """Scan `<repo>/.agents/` and safely migrate capabilities into `store`."""
    repo_resolved = repo_root.resolve()
    repo_scope = repo_scope_for(repo_resolved)
    db_str = str(store.db_path) if store is not None else "<dry-run>"
    report = MigrationReport(
        dry_run=dry_run,
        repo_root=str(repo_resolved),
        repo_scope=repo_scope,
        global_db=db_str,
    )

    agents_dir = repo_resolved / ".agents"
    if not agents_dir.exists() or _is_link_or_junction(agents_dir):
        return report

    agents_root = agents_dir.resolve(strict=True)
    stock_hashes = (
        known_stock_hashes if known_stock_hashes is not None else stock_content_hashes()
    )
    sdd_hashes = legacy_sdd_hashes()
    candidates: list[_Candidate] = []
    purge_only: list[tuple[Path, bool]] = []

    # 1. Record preserved root items
    for entry in sorted(agents_dir.iterdir(), key=lambda p: p.name.casefold()):
        if entry.name.casefold() in PRESERVED_ROOT_ITEMS:
            report.preserved.append(entry.relative_to(repo_resolved).as_posix())

    # 2. Scan skills/
    skills_dir = agents_dir / "skills"
    if skills_dir.is_dir() and not _is_link_or_junction(skills_dir):
        for entry in sorted(skills_dir.iterdir(), key=lambda p: p.name.casefold()):
            rel_entry = entry.relative_to(repo_resolved).as_posix()
            if _is_link_or_junction(entry):
                report.skipped_symlinks.append(rel_entry)
                report.warnings.append(f"Skipped symlink/junction: {rel_entry}")
                continue
            if entry.is_file():
                if entry.name.casefold() == "readme.md":
                    report.preserved.append(rel_entry)
                continue
            if not entry.is_dir():
                continue
            if entry.name.casefold() in LEGACY_SDD_SKILLS_FOLDED:
                skill_md = entry / "SKILL.md"
                key = entry.name.casefold()
                allowed_hashes = set(sdd_hashes["skills"].get(key, []))
                if skill_md.is_file() and not _is_link_or_junction(skill_md):
                    try:
                        raw_sdd = skill_md.read_text(encoding="utf-8")
                        if sha256_text(raw_sdd) in allowed_hashes:
                            purge_only.append((entry, True))
                            continue
                    except (OSError, UnicodeDecodeError):
                        pass
                report.preserved.append(rel_entry)
                report.warnings.append(
                    f"Preserved modified legacy SDD skill {rel_entry}: content hash mismatch"
                )
                continue
            skill_md = entry / "SKILL.md"
            if not skill_md.is_file() or _is_link_or_junction(skill_md):
                report.skipped_malformed.append({"path": rel_entry, "reason": "missing SKILL.md"})
                continue
            try:
                raw = skill_md.read_text(encoding="utf-8")
                if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
                    raise ValueError("SKILL.md exceeds MAX_BODY_BYTES")
                meta, body = _parse_frontmatter(raw)
                name = validate_capability_name(str(meta.get("name", entry.name)).strip().lower())
            except (OSError, UnicodeDecodeError, ValueError, yaml.YAMLError, ValidationError) as e:
                report.skipped_malformed.append({"path": rel_entry, "reason": str(e)})
                report.warnings.append(f"Preserved malformed skill {rel_entry}: {e}")
                continue

            resources = _collect_skill_resources(entry, agents_root)
            candidates.append(
                _Candidate(
                    cap_type="skill",
                    name=name,
                    title=str(meta.get("title") or name.replace("-", " ").title()),
                    summary=_first_summary_line(meta, body, f"Skill {name}"),
                    body=body,
                    tags=[str(t) for t in meta.get("tags", [])]
                    if isinstance(meta.get("tags"), list)
                    else [],
                    metadata={
                        "legacy_path": rel_entry,
                        "version": str(meta.get("version", "1.0.0")),
                    },
                    preconditions=StatePreconditions(),
                    resources=resources,
                    raw_hash=sha256_text(raw),
                    delete_path=entry,
                    is_dir=True,
                )
            )

    # 3. Scan rules/, agents/, workflows/
    folder_type_map = (("rules", "rule"), ("agents", "agent"), ("workflows", "workflow"))
    for folder_name, cap_type in folder_type_map:
        sub_dir = agents_dir / folder_name
        if not sub_dir.is_dir() or _is_link_or_junction(sub_dir):
            continue
        for entry in sorted(sub_dir.iterdir(), key=lambda p: p.name.casefold()):
            rel_entry = entry.relative_to(repo_resolved).as_posix()
            if _is_link_or_junction(entry):
                report.skipped_symlinks.append(rel_entry)
                report.warnings.append(f"Skipped symlink/junction: {rel_entry}")
                continue
            if not entry.is_file() or entry.suffix.casefold() != ".md":
                continue
            if folder_name == "rules" and entry.name.casefold() in PRESERVED_RULE_FILES:
                report.preserved.append(rel_entry)
                continue
            try:
                raw = entry.read_text(encoding="utf-8")
                if len(raw.encode("utf-8")) > MAX_BODY_BYTES:
                    raise ValueError(f"{entry.name} exceeds MAX_BODY_BYTES")
                meta, body = _parse_frontmatter(raw)
                raw_name = str(meta.get("name", entry.stem)).strip().lower().replace("_", "-")
                name = validate_capability_name(raw_name)
            except (OSError, UnicodeDecodeError, ValueError, yaml.YAMLError, ValidationError) as e:
                report.skipped_malformed.append({"path": rel_entry, "reason": str(e)})
                report.warnings.append(f"Preserved malformed {cap_type} {rel_entry}: {e}")
                continue

            candidates.append(
                _Candidate(
                    cap_type=cap_type,
                    name=name,
                    title=str(meta.get("title") or name.replace("-", " ").title()),
                    summary=_first_summary_line(meta, body, f"{cap_type.title()} {name}"),
                    body=body,
                    tags=[str(t) for t in meta.get("tags", [])]
                    if isinstance(meta.get("tags"), list)
                    else [],
                    metadata={"legacy_path": rel_entry},
                    preconditions=StatePreconditions(),
                    resources={},
                    raw_hash=sha256_text(raw),
                    delete_path=entry,
                    is_dir=False,
                )
            )

    # 3b. Scan templates/ for legacy SDD templates (purge only on hash match)
    templates_dir = agents_dir / "templates"
    if templates_dir.is_dir() and not _is_link_or_junction(templates_dir):
        for entry in sorted(templates_dir.iterdir(), key=lambda p: p.name.casefold()):
            rel_entry = entry.relative_to(repo_resolved).as_posix()
            if _is_link_or_junction(entry):
                report.skipped_symlinks.append(rel_entry)
                report.warnings.append(f"Skipped symlink/junction: {rel_entry}")
                continue
            if not entry.is_file() or entry.name.casefold() not in LEGACY_SDD_TEMPLATES_FOLDED:
                continue
            key = entry.name.casefold()
            allowed_hashes = set(sdd_hashes["templates"].get(key, []))
            try:
                raw_tpl = entry.read_text(encoding="utf-8")
                if sha256_text(raw_tpl) in allowed_hashes:
                    purge_only.append((entry, False))
                    continue
            except (OSError, UnicodeDecodeError):
                pass
            report.preserved.append(rel_entry)
            report.warnings.append(
                f"Preserved modified legacy SDD template {rel_entry}: content hash mismatch"
            )

    # 4. Classify imports vs unmodified stock removals
    to_import: list[_Candidate] = []
    for cand in candidates:
        is_unmodified_stock = cand.raw_hash in stock_hashes
        if not is_unmodified_stock:
            to_import.append(cand)
            report.imported.append(
                {
                    "id": make_capability_id(repo_scope, cand.cap_type, cand.name),
                    "type": cand.cap_type,
                    "name": cand.name,
                    "source": cand.delete_path.relative_to(repo_resolved).as_posix(),
                }
            )
        report.removed.append(cand.delete_path.relative_to(repo_resolved).as_posix())
    for purge_path, _ in purge_only:
        report.removed.append(purge_path.relative_to(repo_resolved).as_posix())

    if dry_run:
        return report

    if store is None:
        raise RuntimeError("CapabilityStore is required when dry_run=False.")

    # Phase 1: Durable DB commit BEFORE any deletion
    committed_ids: set[Path] = set()
    for cand in to_import:
        try:
            store.upsert_capability(
                name=cand.name,
                cap_type=cand.cap_type,
                scope=repo_scope,
                title=cand.title,
                summary=cand.summary,
                body=cand.body,
                tags=cand.tags,
                metadata=cand.metadata,
                preconditions=cand.preconditions,
                resources=cand.resources if cand.resources else None,
                origin="migrated",
                version=str(cand.metadata.get("version", "1.0.0")),
            )
            committed_ids.add(cand.delete_path)
        except ValidationError as exc:
            rel = cand.delete_path.relative_to(repo_resolved).as_posix()
            report.skipped_malformed.append({"path": rel, "reason": exc.message})
            report.warnings.append(f"Preserved un-imported {rel}: {exc.message}")
            if rel in report.removed:
                report.removed.remove(rel)

    # Phase 2: Safe deletion strictly inside agents_root
    actually_removed: list[str] = []
    for cand in candidates:
        target = cand.delete_path
        rel = target.relative_to(repo_resolved).as_posix()
        if cand in to_import and target not in committed_ids:
            continue
        if _is_link_or_junction(target):
            report.warnings.append(f"Refused to delete symlink/junction: {rel}")
            continue
        try:
            resolved_target = target.resolve()
            if not resolved_target.is_relative_to(agents_root):
                report.warnings.append(f"Refused path outside .agents/: {rel}")
                continue
            if cand.is_dir:
                shutil.rmtree(target)
            else:
                target.unlink(missing_ok=True)
            actually_removed.append(rel)
        except OSError as exc:
            report.warnings.append(f"Failed deleting {rel}: {exc}")

    for purge_path, is_dir in purge_only:
        rel = purge_path.relative_to(repo_resolved).as_posix()
        if _is_link_or_junction(purge_path):
            report.warnings.append(f"Refused to delete symlink/junction: {rel}")
            continue
        try:
            resolved_target = purge_path.resolve()
            if not resolved_target.is_relative_to(agents_root):
                report.warnings.append(f"Refused path outside .agents/: {rel}")
                continue
            if is_dir:
                shutil.rmtree(purge_path)
            else:
                purge_path.unlink(missing_ok=True)
            actually_removed.append(rel)
        except OSError as exc:
            report.warnings.append(f"Failed deleting {rel}: {exc}")

    # Clean up empty templates/ directory if all legacy templates were purged
    if templates_dir.is_dir() and not _is_link_or_junction(templates_dir):
        try:
            if not any(templates_dir.iterdir()):
                templates_dir.rmdir()
        except OSError:
            pass

    report.removed = actually_removed
    return report
