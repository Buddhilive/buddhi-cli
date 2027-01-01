"""Markdown benchmark report generator (`BENCHMARK.md`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def render_benchmark_md(results: dict[str, Any]) -> str:
    """Format retrieval benchmark results as Markdown with reserved TRMScorer column."""
    lines = [
        "# buddhi-cli v3.0 — Retrieval & Token-Reduction Benchmark",
        "",
        f"- **Dataset:** `{results['dataset']}` (`{results['task_count']}` tasks)",
        f"- **Scorer Backend:** `{results['scorer']}`",
        "- **Baseline:** Ripgrep (or pure-Python fallback) + full-file read of top 5 matched files",
        "",
        "## Summary by Token Budget",
        "",
        "| Budget | Metric | Baseline (grep + full read) | `buddhi-cli` (`DiffusionScorer`) | `TRMScorer` (Phase 5) |",
        "| ---: | :--- | ---: | ---: | ---: |",
    ]
    for row in results["budgets"]:
        b = row["budget"]
        base = row["baseline"]
        bud = row["buddhi"]
        lines.append(
            f"| {b} | File Recall@5 | {base['file_recall_at_5']:.3f} | {bud['file_recall_at_5']:.3f} | n/a (Phase 5) |"
        )
        lines.append(
            f"| {b} | Symbol Recall@10 | {base['symbol_recall_at_10']:.3f} | {bud['symbol_recall_at_10']:.3f} | n/a (Phase 5) |"
        )
        lines.append(
            f"| {b} | Mean Tokens Used | {base['mean_tokens']:.0f} | {bud['mean_tokens']:.0f} | n/a (Phase 5) |"
        )
        lines.append(
            f"| {b} | Token Reduction % | 0.0% | **{bud['token_reduction_pct']:.1f}%** | n/a (Phase 5) |"
        )
        lines.append(
            f"| {b} | p50 Latency (ms) | {base['p50_ms']:.1f} | {bud['p50_ms']:.1f} | n/a (Phase 5) |"
        )
        lines.append(
            f"| {b} | p95 Latency (ms) | {base['p95_ms']:.1f} | {bud['p95_ms']:.1f} | n/a (Phase 5) |"
        )

    lines.extend(
        [
            "",
            "## Reproducibility",
            "",
            "```bash",
            "python -m evals.retrieval --output BENCHMARK.md",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def write_benchmark_report(results: dict[str, Any], output_path: Path) -> Path:
    output_path.write_text(render_benchmark_md(results), encoding="utf-8")
    return output_path
