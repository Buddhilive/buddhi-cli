"""Self-evolving learned filter engine for TokenWise."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from buddhi.tokenwise.filters import apply_deterministic_filter, apply_learned_rule, is_error_line
from buddhi.tokenwise.gemma import draft_rule_with_gemma
from buddhi.tokenwise.store import LearnedRule, TokenWiseStore
from buddhi.tokenwise.tokens import count_tokens

_MAX_PATTERN_LEN = 160
_MAX_PATTERNS = 12


def _sanitize_patterns(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw[:_MAX_PATTERNS]:
        if not isinstance(item, str):
            continue
        pat = item.strip()
        if not pat or len(pat) > _MAX_PATTERN_LEN:
            continue
        try:
            re.compile(pat)
        except re.error:
            continue
        out.append(pat)
    return out


def _heuristic_candidate(samples: list[str]) -> dict[str, Any] | None:
    """Find frequent non-error boilerplate lines appearing across >=60% of samples."""
    if len(samples) < 2:
        return None
    doc_freq: Counter[str] = Counter()
    for sample in samples:
        seen = set()
        for raw_ln in sample.splitlines():
            ln = raw_ln.strip()
            if len(ln) < 12 or is_error_line(ln):
                continue
            # Ignore lines that look like final summaries or unique IDs
            if re.search(r"\b(total|summary|passed|failed)\b", ln, re.IGNORECASE):
                continue
            seen.add(ln)
        for ln in seen:
            doc_freq[ln] += 1

    threshold = max(2, int(len(samples) * 0.6))
    common = [ln for ln, cnt in doc_freq.most_common(_MAX_PATTERNS) if cnt >= threshold]
    drop_patterns = [
        f"^{re.escape(ln)}$" for ln in common if len(re.escape(ln)) + 2 <= _MAX_PATTERN_LEN
    ]
    if not drop_patterns:
        return None
    return {
        "drop_patterns": drop_patterns[:_MAX_PATTERNS],
        "keep_patterns": [],
        "head_lines": 25,
        "tail_lines": 30,
        "notes": (
            f"heuristic boilerplate ({len(drop_patterns)} patterns from {len(samples)} samples)"
        ),
    }


def _validate_candidate(
    command_sig: str,
    candidate: dict[str, Any],
    samples: list[str],
    *,
    min_gain_over_det: float = 0.08,
) -> tuple[bool, float, str]:
    """Validate candidate rule against stored samples.

    Checks:
    - All regex patterns compile cleanly.
    - 100% of error/failure lines are preserved in every sample.
    - Average reduction improves over deterministic baseline by >= min_gain_over_det.
    """
    drops = _sanitize_patterns(candidate.get("drop_patterns"))
    keeps = _sanitize_patterns(candidate.get("keep_patterns"))
    if not drops:
        return False, 0.0, "no_valid_drop_patterns"

    head = max(0, min(80, int(candidate.get("head_lines") or 0)))
    tail = max(0, min(80, int(candidate.get("tail_lines") or 0)))
    probe = LearnedRule(
        rule_id="probe",
        command_sig=command_sig,
        version=0,
        active=False,
        origin="probe",
        drop_patterns=drops,
        keep_patterns=keeps,
        head_lines=head,
        tail_lines=tail,
        min_raw_tokens=200,
        sample_count=len(samples),
        avg_reduction=0.0,
        created_at="",
    )

    rule_reductions: list[float] = []
    det_reductions: list[float] = []
    for sample in samples:
        raw_tok = count_tokens(sample)
        if raw_tok <= 0:
            continue
        expected_errs = {
            ln.strip() for ln in sample.splitlines() if is_error_line(ln) and ln.strip()
        }
        filtered = apply_learned_rule(sample, probe)
        kept_lines = {ln.strip() for ln in filtered.splitlines() if ln.strip()}
        if not expected_errs.issubset(kept_lines):
            return False, 0.0, "dropped_error_lines"

        rule_tok = count_tokens(filtered)
        det_res = apply_deterministic_filter(sample, command_sig)
        det_tok = count_tokens(det_res.text)
        rule_reductions.append(max(0.0, (raw_tok - rule_tok) / raw_tok))
        det_reductions.append(max(0.0, (raw_tok - det_tok) / raw_tok))

    if not rule_reductions:
        return False, 0.0, "empty_samples"
    avg_rule = sum(rule_reductions) / len(rule_reductions)
    avg_det = sum(det_reductions) / len(det_reductions)
    if avg_rule < avg_det + min_gain_over_det:
        return False, avg_rule, f"insufficient_gain ({avg_rule:.2f} vs det {avg_det:.2f})"
    return True, avg_rule, "ok"


def evolve_rules(
    store: TokenWiseStore,
    *,
    min_samples: int = 3,
    use_gemma: bool = True,
) -> list[dict[str, Any]]:
    """Scan event log for poorly reduced command signatures and activate validated rules."""
    outcomes: list[dict[str, Any]] = []
    candidates = store.candidate_signatures(min_samples=min_samples)
    for row in candidates:
        sig = str(row["command_sig"])
        samples = store.get_samples_for_sig(sig, limit=8)
        if len(samples) < 2:
            outcomes.append(
                {"command_sig": sig, "status": "skipped", "reason": "insufficient_blobs"}
            )
            continue

        proposed: dict[str, Any] | None = None
        origin = "heuristic"
        if use_gemma:
            gemma_cand = draft_rule_with_gemma(sig, samples)
            if gemma_cand is not None:
                ok, avg_red, reason = _validate_candidate(sig, gemma_cand, samples)
                if ok:
                    proposed = gemma_cand
                    origin = "gemma"
                else:
                    outcomes.append(
                        {"command_sig": sig, "status": "gemma_rejected", "reason": reason}
                    )

        if proposed is None:
            heur = _heuristic_candidate(samples)
            if heur is None:
                outcomes.append(
                    {"command_sig": sig, "status": "skipped", "reason": "no_boilerplate_found"}
                )
                continue
            ok, avg_red, reason = _validate_candidate(sig, heur, samples)
            if not ok:
                outcomes.append({"command_sig": sig, "status": "rejected", "reason": reason})
                continue
            proposed = heur
            origin = "heuristic"

        rule = store.save_rule(
            command_sig=sig,
            origin=origin,
            drop_patterns=_sanitize_patterns(proposed.get("drop_patterns")),
            keep_patterns=_sanitize_patterns(proposed.get("keep_patterns")),
            head_lines=max(0, min(80, int(proposed.get("head_lines") or 0))),
            tail_lines=max(0, min(80, int(proposed.get("tail_lines") or 0))),
            min_raw_tokens=200,
            sample_count=len(samples),
            avg_reduction=avg_red,
            notes=str(proposed.get("notes") or "")[:200],
            activate=True,
        )
        outcomes.append(
            {
                "command_sig": sig,
                "status": "activated",
                "rule_id": rule.rule_id,
                "version": rule.version,
                "origin": origin,
                "avg_reduction": round(avg_red, 3),
            }
        )
    return outcomes


def list_rules(store: TokenWiseStore, *, command_sig: str | None = None) -> list[LearnedRule]:
    return store.list_rules(command_sig=command_sig)


def disable_rule(store: TokenWiseStore, rule_id: str) -> bool:
    return store.set_rule_active(rule_id, False)


def rollback_rule(store: TokenWiseStore, command_sig: str) -> LearnedRule | None:
    return store.rollback_sig(command_sig)
