"""Stock v2.0.0 capability catalog loader and idempotent seeder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from buddhi.capabilities.store import CapabilityStore
from buddhi.core.models import CapabilityEdge, StatePreconditions
from buddhi.core.paths import make_capability_id

CATALOG_DIR = Path(__file__).resolve().parent.parent / "assets" / "catalog"
BOOTSTRAP_DIR = Path(__file__).resolve().parent.parent / "assets" / "bootstrap"


def load_catalog_manifest(catalog_dir: Path | None = None) -> dict[str, Any]:
    """Load `manifest.json` from the bundled v2.0.0 capability catalog."""
    manifest_path = (catalog_dir or CATALOG_DIR) / "manifest.json"
    if not manifest_path.is_file():
        return {"version": "2.0.0", "capabilities": [], "edges": []}
    return dict(json.loads(manifest_path.read_text(encoding="utf-8")))


def stock_content_hashes(catalog_dir: Path | None = None) -> set[str]:
    """Return normalized content hashes of stock capabilities for migration diffing."""
    manifest = load_catalog_manifest(catalog_dir)
    hashes: set[str] = set()
    for item in manifest.get("capabilities", []):
        h = item.get("legacy_hash")
        if h:
            hashes.add(str(h))
    return hashes


def legacy_sdd_hashes(catalog_dir: Path | None = None) -> dict[str, dict[str, list[str]]]:
    """Load bundled SHA-256 hashes of legacy SDD skills/templates for safe purging."""
    hash_path = (catalog_dir or CATALOG_DIR) / "legacy_sdd_hashes.json"
    if not hash_path.is_file():
        return {"skills": {}, "templates": {}}
    raw = json.loads(hash_path.read_text(encoding="utf-8"))
    return {
        "skills": {k.casefold(): list(v) for k, v in raw.get("skills", {}).items()},
        "templates": {k.casefold(): list(v) for k, v in raw.get("templates", {}).items()},
    }


def seed_global_catalog(
    store: CapabilityStore,
    *,
    catalog_dir: Path | None = None,
) -> dict[str, int]:
    """Idempotently seed builtin global capabilities and edges into `store`.

    Never overwrites nodes whose `origin` is `user`, `migrated`, or `agent-staged`.
    """
    base = catalog_dir or CATALOG_DIR
    manifest = load_catalog_manifest(base)
    seeded = 0
    skipped = 0

    for item in manifest.get("capabilities", []):
        body = str(item.get("body", ""))
        body_file = item.get("body_file")
        if body_file and not body:
            file_path = base / str(body_file)
            if file_path.is_file():
                body = file_path.read_text(encoding="utf-8")

        pre = StatePreconditions.from_dict(item.get("preconditions"))
        _, written = store.upsert_capability(
            name=str(item["name"]),
            cap_type=str(item["type"]),
            scope="global",
            title=str(item.get("title", "")) or None,
            summary=str(item.get("summary", "")),
            body=body,
            tags=[str(t) for t in item.get("tags", [])],
            metadata=dict(item.get("metadata", {})),
            preconditions=pre,
            priority=int(item.get("priority", 50)),
            origin="builtin",
            version=str(item.get("version", "2.0.0")),
            allow_overwrite_builtin=True,
            skip_if_customized=True,
        )
        if written:
            seeded += 1
        else:
            skipped += 1

    edge_count = 0
    for edge in manifest.get("edges", []):
        src = str(edge["source"])
        tgt = str(edge["target"])
        if not src.startswith(("global:", "repo:")):
            src_type, src_name = src.split(":", 1)
            src = make_capability_id("global", src_type, src_name)
        if not tgt.startswith(("global:", "repo:")):
            tgt_type, tgt_name = tgt.split(":", 1)
            tgt = make_capability_id("global", tgt_type, tgt_name)
        inserted = store.add_edge_if_target_exists(
            CapabilityEdge(
                source_id=src,
                target_id=tgt,
                relation=edge["relation"],
                weight=float(edge.get("weight", 1.0)),
                condition=dict(edge.get("condition", {})),
            )
        )
        if inserted:
            edge_count += 1

    return {"seeded": seeded, "skipped": skipped, "edges": edge_count}
