"""Markdown benchmark report generator (`BENCHMARK.md`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _fmt_val(data: dict[str, Any] | None, key: str, fmt: str, fallback: str = "n/a") -> str:
    if not data:
        return fallback
    val = data.get(key)
    if val is None:
        return fallback
    return format(val, fmt)


def render_benchmark_md(results: dict[str, Any]) -> str:
    """Format retrieval benchmark results comparing Baseline, Diffusion, TRM, and Hybrid."""
    lines = [
        "# buddhi-cli v3.0 — Retrieval & Token-Reduction Benchmark",
        "",
        f"- **Dataset:** `{results['dataset']}` (`{results['task_count']}` tasks)",
        f"- **Evaluation Mode:** `{results['scorer']}`",
        "- **Baseline:** Ripgrep (or pure-Python fallback) + full-file read of top 5 matched files",
        "",
        "## Summary by Token Budget",
        "",
        (
            "| Budget | Metric | Baseline (grep + full read) | "
            "`buddhi-cli` (`DiffusionScorer`) | "
            "`buddhi-cli` (`TRMScorer / buddhi-trm.onnx`) | "
            "`buddhi-cli` (`HybridScorer`) |"
        ),
        "| ---: | :--- | ---: | ---: | ---: | ---: |",
    ]
    for row in results["budgets"]:
        b = row["budget"]
        base = row["baseline"]
        bud = row.get("buddhi")
        trm = row.get("trm")
        hyb = row.get("hybrid")
        trm_tag = ""
        if trm and trm.get("backend") == "diffusion":
            trm_tag = " (fallback)"
        hyb_tag = ""
        if hyb and hyb.get("backend") == "diffusion":
            hyb_tag = " (fallback)"

        lines.append(
            f"| {b} | File Recall@5 | {base['file_recall_at_5']:.3f} | "
            f"{_fmt_val(bud, 'file_recall_at_5', '.3f')} | "
            f"{_fmt_val(trm, 'file_recall_at_5', '.3f')}{trm_tag} | "
            f"{_fmt_val(hyb, 'file_recall_at_5', '.3f')}{hyb_tag} |"
        )
        lines.append(
            f"| {b} | Symbol Recall@10 | {base['symbol_recall_at_10']:.3f} | "
            f"{_fmt_val(bud, 'symbol_recall_at_10', '.3f')} | "
            f"{_fmt_val(trm, 'symbol_recall_at_10', '.3f')}{trm_tag} | "
            f"{_fmt_val(hyb, 'symbol_recall_at_10', '.3f')}{hyb_tag} |"
        )
        lines.append(
            f"| {b} | Mean Tokens Used | {base['mean_tokens']:.0f} | "
            f"{_fmt_val(bud, 'mean_tokens', '.0f')} | "
            f"{_fmt_val(trm, 'mean_tokens', '.0f')}{trm_tag} | "
            f"{_fmt_val(hyb, 'mean_tokens', '.0f')}{hyb_tag} |"
        )
        bud_red = f"**{bud['token_reduction_pct']:.1f}%**" if bud else "n/a"
        trm_red = f"**{trm['token_reduction_pct']:.1f}%**{trm_tag}" if trm else "n/a"
        hyb_red = f"**{hyb['token_reduction_pct']:.1f}%**{hyb_tag}" if hyb else "n/a"
        lines.append(
            f"| {b} | Token Reduction % | 0.0% | {bud_red} | {trm_red} | {hyb_red} |"
        )
        lines.append(
            f"| {b} | p50 Latency (ms) | {base['p50_ms']:.1f} | "
            f"{_fmt_val(bud, 'p50_ms', '.1f')} | "
            f"{_fmt_val(trm, 'p50_ms', '.1f')}{trm_tag} | "
            f"{_fmt_val(hyb, 'p50_ms', '.1f')}{hyb_tag} |"
        )
        lines.append(
            f"| {b} | p95 Latency (ms) | {base['p95_ms']:.1f} | "
            f"{_fmt_val(bud, 'p95_ms', '.1f')} | "
            f"{_fmt_val(trm, 'p95_ms', '.1f')}{trm_tag} | "
            f"{_fmt_val(hyb, 'p95_ms', '.1f')}{hyb_tag} |"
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
