"""Lean Spec-Driven Development (SDD) scaffolding service."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from buddhi.core.hashing import utc_now_iso
from buddhi.core.paths import resolve_repo_root


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:40] or "feature"


def _specs_root(repo_root: Path) -> Path:
    return repo_root / ".buddhi" / "specs"


def _next_feature_num(specs_dir: Path) -> str:
    if not specs_dir.is_dir():
        return "001"
    nums: list[int] = []
    for child in specs_dir.iterdir():
        if child.is_dir():
            m = re.match(r"^(\d{3})-", child.name)
            if m:
                nums.append(int(m.group(1)))
    return f"{(max(nums) + 1) if nums else 1:03d}"


def _active_feature_dir(repo_root: Path) -> Path:
    specs_dir = _specs_root(repo_root)
    if not specs_dir.is_dir():
        raise FileNotFoundError(f"No specs directory at {specs_dir}")
    candidates = sorted(
        (d for d in specs_dir.iterdir() if d.is_dir() and (d / "spec.md").is_file()),
        key=lambda p: p.name,
    )
    if not candidates:
        raise FileNotFoundError("No initialized feature spec found under .buddhi/specs/")
    return candidates[-1]


def _render_template(repo_root: Path, name: str, fallback: str) -> str:
    tmpl = repo_root / ".agents" / "templates" / name
    if tmpl.is_file():
        return tmpl.read_text(encoding="utf-8")
    return fallback


def create_feature(title: str, *, root: Path | None = None) -> dict[str, Any]:
    repo_root = resolve_repo_root(root)
    specs_dir = _specs_root(repo_root)
    specs_dir.mkdir(parents=True, exist_ok=True)
    num = _next_feature_num(specs_dir)
    branch_name = f"{num}-{_slugify(title)}"
    feature_dir = specs_dir / branch_name
    feature_dir.mkdir(parents=True, exist_ok=True)
    spec_file = feature_dir / "spec.md"
    if not spec_file.exists():
        template = _render_template(
            repo_root,
            "spec-template.md",
            f"# Feature Specification: {title}\n\n"
            f"**Feature Branch**: `{branch_name}`\n**Created**: {utc_now_iso()[:10]}\n\n"
            "## User Scenarios & Testing\n\n## Requirements\n\n## Success Criteria\n",
        )
        spec_file.write_text(template, encoding="utf-8")
    return {
        "BRANCH_NAME": branch_name,
        "FEATURE_NUM": num,
        "FEATURE_DIR": str(feature_dir),
        "SPEC_FILE": str(spec_file),
    }


def setup_plan(*, root: Path | None = None) -> dict[str, Any]:
    repo_root = resolve_repo_root(root)
    feature_dir = _active_feature_dir(repo_root)
    spec_file = feature_dir / "spec.md"
    plan_file = feature_dir / "plan.md"
    if not plan_file.exists():
        template = _render_template(
            repo_root,
            "plan-template.md",
            "# Implementation Plan\n\n## Summary\n\n## Technical Context\n",
        )
        plan_file.write_text(template, encoding="utf-8")
    return {
        "FEATURE_SPEC": str(spec_file),
        "IMPL_PLAN": str(plan_file),
        "SPECS_DIR": str(feature_dir),
        "BRANCH": feature_dir.name,
    }


def setup_tasks(*, root: Path | None = None) -> dict[str, Any]:
    repo_root = resolve_repo_root(root)
    feature_dir = _active_feature_dir(repo_root)
    tasks_tmpl = repo_root / ".agents" / "templates" / "tasks-template.md"
    avail = [
        name
        for name in ("research.md", "data-model.md", "quickstart.md")
        if (feature_dir / name).is_file()
    ]
    return {
        "FEATURE_DIR": str(feature_dir),
        "AVAILABLE_DOCS": avail,
        "TASKS_TEMPLATE": str(tasks_tmpl),
        "TASKS_TEMPLATE_CONTENT": (
            tasks_tmpl.read_text(encoding="utf-8") if tasks_tmpl.is_file() else ""
        ),
    }


def check_prerequisites(
    *,
    require_tasks: bool = False,
    include_tasks: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    repo_root = resolve_repo_root(root)
    feature_dir = _active_feature_dir(repo_root)
    if require_tasks and not (feature_dir / "tasks.md").is_file():
        raise FileNotFoundError(f"Missing tasks.md in {feature_dir}")
    avail: list[str] = []
    if include_tasks and (feature_dir / "tasks.md").is_file():
        avail.append("tasks.md")
    for name in ("research.md", "data-model.md", "quickstart.md"):
        if (feature_dir / name).is_file():
            avail.append(name)
    return {"FEATURE_DIR": str(feature_dir), "AVAILABLE_DOCS": avail}
