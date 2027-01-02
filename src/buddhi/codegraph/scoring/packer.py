"""3-tier BudgetedSlicePacker strictly enforcing max_tokens."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from buddhi.codegraph.scoring.protocol import NodeProbabilityMask
from buddhi.core.tokens import count_tokens, truncate_to_tokens


class BudgetedSlicePacker:
    """Packs scored graph nodes greedily into 3 tiers within `max_tokens`.

    - Tier 1 (top 60% of budget): Full source code slice (`start_line`..`end_line`).
    - Tier 2 (next 25% of budget): Signature + docstring skeleton.
    - Tier 3 (remaining 15% of budget): Folded entity ID + 1-hop edge list.
    """

    def __init__(self, repo_root: Path | None = None) -> None:
        self.repo_root = Path(repo_root).resolve() if repo_root else None
        self._file_cache: dict[str, list[str]] = {}

    def _read_lines(self, rel_path: str) -> list[str]:
        if rel_path in self._file_cache:
            return self._file_cache[rel_path]
        if self.repo_root is None or not rel_path:
            return []
        fpath = self.repo_root / rel_path
        if not fpath.is_file():
            return []
        try:
            lines = fpath.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        self._file_cache[rel_path] = lines
        return lines

    def _full_slice(self, meta: dict[str, Any]) -> str:
        rel_path = str(meta.get("file_path") or "")
        start = max(1, int(meta.get("start_line") or 1))
        end = max(start, int(meta.get("end_line") or start))
        kind = str(meta.get("kind") or "node")
        name = str(meta.get("name") or meta.get("id") or "")
        header = f"### {kind} `{name}` ({rel_path}:{start}-{end})"
        lines = self._read_lines(rel_path)
        if lines and start <= len(lines):
            # Cap single node slice at 80 lines to avoid one giant file dominating Tier 1
            clipped_end = min(len(lines), end, start + 79)
            body = "\n".join(lines[start - 1 : clipped_end])
            if end > clipped_end:
                body += f"\n# ... ({end - clipped_end} more lines)"
            return f"{header}\n```\n{body}\n```"
        sig = str(meta.get("signature") or "").strip()
        return f"{header}\n`{sig}`" if sig else header

    def _skeleton_slice(self, meta: dict[str, Any]) -> str:
        rel_path = str(meta.get("file_path") or "")
        start = max(1, int(meta.get("start_line") or 1))
        end = max(start, int(meta.get("end_line") or start))
        sig = str(meta.get("signature") or "").strip() or str(meta.get("name") or "")
        lines = self._read_lines(rel_path)
        doc_line = ""
        if lines and start < len(lines):
            nxt = lines[start].strip()
            if nxt.startswith(('"""', "'''", "//", "#", "/*")):
                doc_line = f"  // {nxt[:100]}"
        base = f"- `{meta.get('id')}` ({rel_path}:{start}-{end}): `{sig[:140]}`"
        return f"{base}\n{doc_line}" if doc_line else base

    def _folded_slice(
        self,
        nid: str,
        edges_by_node: dict[str, list[str]],
    ) -> str:
        neighbors = edges_by_node.get(nid, [])
        if neighbors:
            return f"- `{nid}` -> {', '.join(neighbors[:4])}"
        return f"- `{nid}`"

    def pack(
        self,
        mask: NodeProbabilityMask,
        node_meta: dict[str, dict[str, Any]],
        edges: list[dict[str, Any]],
        *,
        max_tokens: int = 4000,
        min_nodes: int = 3,
    ) -> dict[str, Any]:
        budget = max(64, int(max_tokens))
        t1_budget = int(budget * 0.60)
        t2_budget = int(budget * 0.25)
        t3_budget = budget - t1_budget - t2_budget

        # Build compact 1-hop adjacency label map for Tier 3
        edges_by_node: dict[str, list[str]] = {}
        for e in edges:
            src = str(e.get("source_id") or "")
            tgt = str(e.get("target_id") or "")
            kind = str(e.get("kind") or "")
            if src and tgt and kind != "member_of":
                edges_by_node.setdefault(src, []).append(f"{kind}:{tgt}")

        ranked = sorted(mask.scores.items(), key=lambda kv: kv[1], reverse=True)
        eligible: list[tuple[str, float, dict[str, Any]]] = []
        for nid, score in ranked:
            meta = node_meta.get(nid)
            if not meta:
                continue
            kind = str(meta.get("kind") or "")
            if kind in {"project", "folder", "package"}:
                continue
            eligible.append((nid, float(score), meta))

        top_score = eligible[0][1] if eligible else 0.0
        min_prob = max(0.05, top_score * 0.10)

        tier1: list[str] = []
        tier2: list[str] = []
        tier3: list[str] = []
        t1_tok = t2_tok = t3_tok = 0
        matched_files: set[str] = set()
        selected_ids: list[str] = []

        for nid, score, meta in eligible:
            if len(selected_ids) >= min_nodes and score < min_prob:
                break
            kind = str(meta.get("kind") or "")
            rel_path = str(meta.get("file_path") or "")

            # Tier 1: full source slice (skip huge 'file' nodes if symbol nodes exist)
            if t1_tok < t1_budget and kind != "file":
                block = self._full_slice(meta)
                btok = count_tokens(block) + 2
                if t1_tok + btok <= t1_budget:
                    tier1.append(block)
                    t1_tok += btok
                    selected_ids.append(nid)
                    if rel_path:
                        matched_files.add(rel_path)
                    continue

            # Tier 2: signature + docstring skeleton
            if t2_tok < t2_budget:
                block = self._skeleton_slice(meta)
                btok = count_tokens(block) + 1
                if t2_tok + btok <= t2_budget:
                    tier2.append(block)
                    t2_tok += btok
                    selected_ids.append(nid)
                    if rel_path:
                        matched_files.add(rel_path)
                    continue

            # Tier 3: folded entity ID + 1-hop edge list
            if t3_tok < t3_budget:
                block = self._folded_slice(nid, edges_by_node)
                btok = count_tokens(block) + 1
                if t3_tok + btok <= t3_budget:
                    tier3.append(block)
                    t3_tok += btok
                    selected_ids.append(nid)
                    if rel_path:
                        matched_files.add(rel_path)
                    continue

            if t1_tok >= t1_budget and t2_tok >= t2_budget and t3_tok >= t3_budget:
                break

        sections: list[str] = []
        if tier1:
            sections.append("## Tier 1: Full Slices\n" + "\n\n".join(tier1))
        if tier2:
            sections.append("## Tier 2: Signatures & Skeletons\n" + "\n".join(tier2))
        if tier3:
            sections.append("## Tier 3: Folded Neighbors\n" + "\n".join(tier3))
        text = "\n\n".join(sections)

        # Enforce strict max_tokens ceiling
        tok_used = count_tokens(text)
        if tok_used > budget:
            text, _ = truncate_to_tokens(text, budget)
            tok_used = count_tokens(text)

        # Baseline = sum of full-file tokens for matched files
        baseline_tokens = 0
        for rel in matched_files:
            flines = self._read_lines(rel)
            if flines:
                baseline_tokens += count_tokens("\n".join(flines))
        baseline_tokens = max(baseline_tokens, tok_used)

        return {
            "context": text,
            "tokens_returned": tok_used,
            "baseline_raw_tokens": baseline_tokens,
            "tokens_saved": max(0, baseline_tokens - tok_used),
            "tier_counts": {
                "tier1": len(tier1),
                "tier2": len(tier2),
                "tier3": len(tier3),
            },
            "selected_nodes": selected_ids,
            "matched_files": sorted(matched_files),
            "backend": mask.backend,
            "steps": mask.steps,
            "scorer_latency_ms": mask.latency_ms,
        }
