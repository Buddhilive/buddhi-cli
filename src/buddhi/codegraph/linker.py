"""Confidence-scored call/import linker cascade, hierarchy synthesis & git co-change miner."""

from __future__ import annotations

import subprocess
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from buddhi.codegraph.languages import is_test_file
from buddhi.codegraph.models import (
    ExtractedEdge,
    ExtractedNode,
    RawCall,
    RawImport,
    RawReference,
)

# REQ-2.3 Confidence cascade weights
CONF_IMPORT_MAP = 0.95
CONF_IMPORT_SUFFIX = 0.88
CONF_SAME_MODULE = 0.82
CONF_RECEIVER_METHOD = 0.80
CONF_UNIQUE_NAME = 0.72
CONF_SUFFIX_MATCH = 0.60
CONF_FUZZY = 0.42


def synthesize_hierarchy(
    repo_root: Path,
    nodes: list[ExtractedNode],
    edges: list[ExtractedEdge],
) -> tuple[list[ExtractedNode], list[ExtractedEdge]]:
    """Add `project` and `folder` nodes and structural `contains` edges for file paths."""
    existing_ids = {n.id for n in nodes}
    new_nodes: list[ExtractedNode] = []
    new_edges: list[ExtractedEdge] = []

    proj_id = f"project:{repo_root.name}"
    if proj_id not in existing_ids:
        existing_ids.add(proj_id)
        new_nodes.append(
            ExtractedNode(
                id=proj_id,
                kind="project",
                name=repo_root.name,
                qualified_name=repo_root.name,
                file_path="",
                language="",
                start_line=1,
                end_line=1,
            )
        )

    for node in nodes:
        if node.kind != "file" or not node.file_path:
            continue
        parts = node.file_path.split("/")
        parent_id = proj_id
        for idx in range(len(parts) - 1):
            folder_rel = "/".join(parts[: idx + 1])
            folder_id = f"folder:{folder_rel}"
            if folder_id not in existing_ids:
                existing_ids.add(folder_id)
                new_nodes.append(
                    ExtractedNode(
                        id=folder_id,
                        kind="folder",
                        name=parts[idx],
                        qualified_name=folder_rel,
                        file_path=folder_rel,
                        language="",
                        start_line=1,
                        end_line=1,
                        parent_id=parent_id,
                    )
                )
                new_edges.append(ExtractedEdge(parent_id, folder_id, "contains", "contains"))
            parent_id = folder_id
        new_edges.append(ExtractedEdge(parent_id, node.id, "contains", "contains"))

    return nodes + new_nodes, edges + new_edges


def _build_symbol_indexes(
    nodes: list[ExtractedNode],
) -> tuple[
    dict[str, ExtractedNode],
    dict[str, list[ExtractedNode]],
    dict[str, list[ExtractedNode]],
    dict[str, list[ExtractedNode]],
    dict[str, str],
]:
    by_id: dict[str, ExtractedNode] = {}
    by_name: dict[str, list[ExtractedNode]] = defaultdict(list)
    by_file: dict[str, list[ExtractedNode]] = defaultdict(list)
    by_suffix: dict[str, list[ExtractedNode]] = defaultdict(list)
    module_to_file_id: dict[str, str] = {}

    for n in nodes:
        by_id[n.id] = n
        if n.kind in {"class", "interface", "enum", "type", "function", "method"}:
            by_name[n.name].append(n)
            by_file[n.file_path].append(n)
            short_q = n.qualified_name.rsplit("::", 1)[-1]
            by_suffix[short_q].append(n)
        elif n.kind == "file" and n.file_path:
            stem = n.file_path.rsplit(".", 1)[0].replace("/", ".")
            module_to_file_id[stem] = n.id
            if stem.endswith(".__init__"):
                module_to_file_id[stem[: -len(".__init__")]] = n.id
            # Register trailing suffixes for import resolution (e.g. `buddhi.core.paths`)
            segs = stem.split(".")
            for i in range(1, min(len(segs), 4)):
                module_to_file_id.setdefault(".".join(segs[i:]), n.id)
            module_to_file_id.setdefault(segs[-1], n.id)

    return by_id, by_name, by_file, by_suffix, module_to_file_id


def resolve_links(
    *,
    nodes: list[ExtractedNode],
    existing_edges: list[ExtractedEdge],
    raw_imports: list[RawImport],
    raw_calls: list[RawCall],
    raw_refs: list[RawReference],
) -> list[ExtractedEdge]:
    """Resolve raw imports, calls, references, and heuristic test edges with confidence scores."""
    by_id, by_name, by_file, by_suffix, mod_to_file = _build_symbol_indexes(nodes)
    edges = list(existing_edges)
    seen_edges: set[tuple[str, str, str]] = {(e.source_id, e.target_id, e.kind) for e in edges}

    def _add(
        src: str,
        tgt: str,
        kind: str,
        context: str,
        score: float,
        confidence: str = "INFERRED",
        resolved: bool = True,
    ) -> None:
        if src == tgt:
            return
        key = (src, tgt, kind)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append(
            ExtractedEdge(
                source_id=src,
                target_id=tgt,
                kind=kind,
                context=context,
                confidence=confidence,
                confidence_score=round(score, 3),
                resolved=resolved,
            )
        )

    # 1. Resolve imports and build per-file import map: file_path -> {local_name: target_file_id}
    import_map: dict[str, dict[str, str]] = defaultdict(dict)
    for imp in raw_imports:
        clean_mod = imp.module.lstrip(".").replace("/", ".")
        target_fid = mod_to_file.get(clean_mod)
        if target_fid is None and "." in clean_mod:
            parts = clean_mod.split(".")
            for i in range(1, len(parts)):
                cand = ".".join(parts[i:])
                if cand in mod_to_file:
                    target_fid = mod_to_file[cand]
                    break
        if target_fid:
            _add(
                imp.source_file_id,
                target_fid,
                "imports",
                "import_map",
                CONF_IMPORT_MAP,
                "EXTRACTED",
            )
            if imp.symbol:
                local = imp.alias or imp.symbol
                import_map[imp.file_path][local] = target_fid
            elif clean_mod:
                local = imp.alias or clean_mod.rsplit(".", 1)[-1]
                import_map[imp.file_path][local] = target_fid

    # Helper: resolve symbol name from a caller file using the REQ-2.3 cascade
    def _resolve_symbol(
        name: str,
        caller_file: str,
        receiver: str | None = None,
    ) -> tuple[str | None, float, str]:
        f_imports = import_map.get(caller_file, {})

        # Strategy 1: direct import map match
        if name in f_imports:
            target_file_id = f_imports[name]
            target_file = by_id[target_file_id].file_path if target_file_id in by_id else ""
            for cand in by_file.get(target_file, ()):
                if cand.name == name:
                    return cand.id, CONF_IMPORT_MAP, "import_map"

        # Strategy 2: receiver in import map (e.g. `store.replace_all`)
        if receiver:
            recv_root = receiver.split(".")[0]
            if recv_root in f_imports:
                target_file_id = f_imports[recv_root]
                target_file = by_id[target_file_id].file_path if target_file_id in by_id else ""
                for cand in by_file.get(target_file, ()):
                    if cand.name == name:
                        return cand.id, CONF_IMPORT_SUFFIX, "import_suffix"

        # Strategy 3: same module
        for cand in by_file.get(caller_file, ()):
            if cand.name == name:
                return cand.id, CONF_SAME_MODULE, "same_module"

        # Strategy 4: receiver method suffix (e.g. `self.foo` -> method `.foo` in same file)
        if receiver in {"self", "cls", "this"}:
            for cand in by_file.get(caller_file, ()):
                if cand.kind == "method" and cand.name == name:
                    return cand.id, CONF_RECEIVER_METHOD, "receiver_method"

        # Strategy 5: unique global symbol name
        matches = by_name.get(name, ())
        if len(matches) == 1:
            return matches[0].id, CONF_UNIQUE_NAME, "unique_name"

        # Strategy 6: qualified suffix match
        if receiver:
            suffix = f"{receiver.rsplit('.', 1)[-1]}.{name}"
            s_matches = by_suffix.get(suffix, ())
            if len(s_matches) == 1:
                return s_matches[0].id, CONF_SUFFIX_MATCH, "suffix_match"

        # Strategy 7: bounded fuzzy fallback (only for small ambiguous pools)
        if 1 < len(matches) <= 3:
            # Prefer symbol in same top-level directory
            caller_dir = caller_file.split("/", 1)[0]
            for cand in matches:
                if cand.file_path.split("/", 1)[0] == caller_dir:
                    return cand.id, CONF_FUZZY, "fuzzy"

        return None, 0.0, "unresolved"

    # 2. Resolve calls (calls / async_calls / http_calls)
    for call in raw_calls:
        if call.is_http:
            edge_kind = "http_calls"
        elif call.is_async:
            edge_kind = "async_calls"
        else:
            edge_kind = "calls"

        tgt_id, score, ctx = _resolve_symbol(call.callee_name, call.file_path, call.receiver)
        if tgt_id:
            _add(call.source_id, tgt_id, edge_kind, ctx, score, "INFERRED", True)
        elif call.is_http:
            ext_id = f"http:{call.receiver or 'ext'}.{call.callee_name}"
            _add(call.source_id, ext_id, "http_calls", "external_http", 0.7, "EXTRACTED", False)

    # 3. Resolve references (inherits / implements / decorates / uses_type / throws)
    for ref in raw_refs:
        short = ref.target_name.rsplit(".", 1)[-1]
        tgt_id, score, ctx = _resolve_symbol(short, ref.file_path)
        if tgt_id:
            _add(ref.source_id, tgt_id, ref.kind, ctx, score, "INFERRED", True)

    # 4. Heuristic `tests` edges connecting test files to source files
    source_by_stem: dict[str, str] = {}
    test_files: list[ExtractedNode] = []
    for n in nodes:
        if n.kind != "file" or not n.file_path:
            continue
        if is_test_file(n.file_path):
            test_files.append(n)
        else:
            stem = n.name.rsplit(".", 1)[0].casefold()
            source_by_stem.setdefault(stem, n.id)

    for tf in test_files:
        base = tf.name.rsplit(".", 1)[0].casefold()
        for prefix in ("test_",):
            if base.startswith(prefix):
                base = base[len(prefix) :]
        for suffix in ("_test", "_tests", ".test", ".spec"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
        src_fid = source_by_stem.get(base)
        if src_fid:
            _add(tf.id, src_fid, "tests", "name_match", 0.78, "INFERRED", True)

    return edges


def mine_git_cochanges(
    repo_root: Path,
    nodes: list[ExtractedNode],
    *,
    max_commits: int = 100,
    min_cochanges: int = 2,
) -> list[ExtractedEdge]:
    """Mine bounded git-log `file_changes_with` edges over recent commits."""
    if not (repo_root / ".git").exists():
        return []
    file_ids = {n.file_path: n.id for n in nodes if n.kind == "file" and n.file_path}
    if not file_ids:
        return []

    try:
        proc = subprocess.run(
            ["git", "log", f"-n{max_commits}", "--name-only", "--pretty=format:---COMMIT---"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    if proc.returncode != 0 or not proc.stdout:
        return []

    pair_counts: Counter[tuple[str, str]] = Counter()
    for block in proc.stdout.split("---COMMIT---"):
        changed = sorted(
            {
                line.strip().replace("\\", "/")
                for line in block.splitlines()
                if line.strip() and line.strip().replace("\\", "/") in file_ids
            }
        )
        # Skip huge bulk commits (e.g. formatting/renames) to avoid noisy O(n^2) cliques
        if 2 <= len(changed) <= 15:
            for a, b in combinations(changed, 2):
                pair_counts[(a, b)] += 1

    out: list[ExtractedEdge] = []
    for (a, b), count in pair_counts.items():
        if count >= min_cochanges:
            score = min(0.95, 0.45 + 0.1 * count)
            out.append(
                ExtractedEdge(
                    source_id=file_ids[a],
                    target_id=file_ids[b],
                    kind="file_changes_with",
                    context=f"cochange:{count}",
                    confidence="INFERRED",
                    confidence_score=round(score, 3),
                    resolved=True,
                )
            )
    return out
