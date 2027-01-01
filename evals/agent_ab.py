"""A/B harness to compare Vanilla vs buddhi-cli MCP+hooks sessions via Metrics DB."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from buddhi.metrics import MetricsStore


def summarize_session_delta(
    vanilla_events: list[dict[str, Any]],
    buddhi_events: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute token and tool-call deltas between two lists of session events."""
    v_tokens = sum(int(e.get("est_tokens") or 0) for e in vanilla_events)
    b_tokens = sum(
        int(e.get("tokens_returned") or e.get("est_tokens") or 0) for e in buddhi_events
    )
    v_calls = len(vanilla_events)
    b_calls = len(buddhi_events)
    delta_tokens = v_tokens - b_tokens
    pct = (delta_tokens / v_tokens * 100.0) if v_tokens > 0 else 0.0
    return {
        "vanilla": {"tool_calls": v_calls, "tokens": v_tokens},
        "buddhi": {"tool_calls": b_calls, "tokens": b_tokens},
        "delta_tokens": delta_tokens,
        "token_reduction_pct": round(pct, 1),
        "delta_tool_calls": v_calls - b_calls,
    }


def export_ab_from_db(
    metrics_db: Path,
    *,
    vanilla_session: str,
    buddhi_session: str,
) -> dict[str, Any]:
    store = MetricsStore(metrics_db)
    events = store.query_recent_events(days=None, limit=10_000)
    v_events = [e for e in events if e.get("session_id") == vanilla_session]
    b_events = [e for e in events if e.get("session_id") == buddhi_session]
    return {
        "vanilla_session": vanilla_session,
        "buddhi_session": buddhi_session,
        **summarize_session_delta(v_events, b_events),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export Vanilla vs buddhi-cli A/B deltas.")
    parser.add_argument("--metrics-db", type=Path, required=True)
    parser.add_argument("--vanilla-session", required=True)
    parser.add_argument("--buddhi-session", required=True)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    report = export_ab_from_db(
        args.metrics_db,
        vanilla_session=args.vanilla_session,
        buddhi_session=args.buddhi_session,
    )
    payload = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(payload + "\n", encoding="utf-8")
        print(f"Wrote A/B report to {args.output}")
    else:
        print(payload)


if __name__ == "__main__":
    main()
