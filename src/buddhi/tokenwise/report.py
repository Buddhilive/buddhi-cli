"""Savings card and report rendering for TokenWise metrics."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from buddhi.tokenwise.store import TokenWiseStore
from buddhi.tokenwise.tokens import estimator_name


def format_savings_card(raw_tokens: int, out_tokens: int, blob_id: str) -> str:
    """Format the one-line savings & recall card appended to overwritten output."""
    if raw_tokens <= 0:
        pct = 0
    else:
        pct = max(0, round(((raw_tokens - out_tokens) / raw_tokens) * 100))
    return f"[tokenwise: -{pct}%, {raw_tokens}->{out_tokens} tok, recall {blob_id}]"


def build_report_data(store: TokenWiseStore, *, days: int | None = None) -> dict[str, Any]:
    """Aggregate TokenWise event metrics into a structured summary dict."""
    events = store.fetch_events(days=days)
    total_raw = 0
    total_out = 0
    total_saved = 0
    engine_counts: Counter[str] = Counter()
    engine_saved: Counter[str] = Counter()
    fallback_counts: Counter[str] = Counter()
    by_cmd: dict[str, dict[str, int]] = defaultdict(
        lambda: {"events": 0, "raw_tokens": 0, "out_tokens": 0, "saved_tokens": 0}
    )

    for ev in events:
        raw = int(ev.get("raw_tokens") or 0)
        out = int(ev.get("out_tokens") or 0)
        saved = int(ev.get("saved_tokens") or 0)
        eng = str(ev.get("engine") or "unknown")
        sig = str(ev.get("command_sig") or ev.get("tool_name") or "other")
        fb = ev.get("fallback_reason")

        total_raw += raw
        total_out += out
        total_saved += saved
        engine_counts[eng] += 1
        engine_saved[eng] += saved
        if fb:
            fallback_counts[str(fb)] += 1

        bucket = by_cmd[sig]
        bucket["events"] += 1
        bucket["raw_tokens"] += raw
        bucket["out_tokens"] += out
        bucket["saved_tokens"] += saved

    pct_saved = round((total_saved / total_raw) * 100, 1) if total_raw > 0 else 0.0
    per_command = sorted(
        (
            {
                "command_sig": sig,
                **stats,
                "pct_saved": round((stats["saved_tokens"] / stats["raw_tokens"]) * 100, 1)
                if stats["raw_tokens"] > 0
                else 0.0,
            }
            for sig, stats in by_cmd.items()
        ),
        key=lambda r: int(r["saved_tokens"]),  # type: ignore[call-overload]
        reverse=True,
    )
    active_rules = [r for r in store.list_rules() if r.active]
    return {
        "estimator": estimator_name(),
        "events": len(events),
        "total_raw_tokens": total_raw,
        "total_out_tokens": total_out,
        "total_saved_tokens": total_saved,
        "pct_saved": pct_saved,
        "engines": {
            eng: {"events": engine_counts[eng], "saved_tokens": engine_saved[eng]}
            for eng in sorted(engine_counts)
        },
        "fallbacks": dict(fallback_counts.most_common()),
        "active_rules": len(active_rules),
        "by_command": per_command,
    }


def render_report_text(data: dict[str, Any]) -> str:
    """Render report dict as concise readable terminal text."""
    lines = [
        f"TokenWise Savings Report (estimator: {data['estimator']})",
        f"  Events:       {data['events']}",
        f"  Raw tokens:   {data['total_raw_tokens']:,}",
        f"  Output tok:   {data['total_out_tokens']:,}",
        f"  Saved tokens: {data['total_saved_tokens']:,} ({data['pct_saved']}%)",
        f"  Active rules: {data['active_rules']}",
    ]
    if data["engines"]:
        lines.append("\nBy Engine:")
        for eng, info in data["engines"].items():
            lines.append(
                f"  {eng:<15} {info['events']:>5} events   {info['saved_tokens']:>9,} saved"
            )
    if data["fallbacks"]:
        lines.append("\nGemma Fallbacks:")
        for reason, cnt in data["fallbacks"].items():
            lines.append(f"  {reason:<22} {cnt}")
    if data["by_command"]:
        lines.append("\nTop Commands:")
        for row in data["by_command"][:15]:
            lines.append(
                f"  {row['command_sig']:<20} {row['events']:>4}x  "
                f"{row['saved_tokens']:>8,} saved ({row['pct_saved']:>4.1f}%)"
            )
    return "\n".join(lines)
