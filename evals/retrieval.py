"""Retrieval benchmark comparing Baseline, DiffusionScorer, TRMScorer, and HybridScorer."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

from buddhi.codegraph.builder import build_code_graph
from buddhi.codegraph.languages import IGNORED_DIRS
from buddhi.codegraph.scoring import DiffusionScorer, HybridScorer, TRMScorer
from buddhi.codegraph.scoring.neighborhood import get_scored_context
from buddhi.codegraph.store import CodeGraphStore
from buddhi.core.paths import code_graph_db_path
from buddhi.core.tokens import count_tokens
from evals.report import write_benchmark_report


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return float(s[idx])


def _baseline_grep_read(repo_root: Path, query: str, *, top_k: int = 5) -> dict[str, Any]:
    """Run ripgrep (or Python scan fallback) and read top `top_k` matched files in full."""
    t0 = time.perf_counter_ns()
    counts: dict[str, int] = {}
    rg = shutil.which("rg")
    if rg:
        try:
            proc = subprocess.run(
                [rg, "-c", "--no-messages", "--fixed-strings", query, "src"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
            )
            for ln in proc.stdout.splitlines():
                if ":" in ln:
                    fp, cnt = ln.rsplit(":", 1)
                    try:
                        counts[fp.replace("\\", "/")] = int(cnt)
                    except ValueError:
                        continue
        except (OSError, subprocess.SubprocessError):
            counts = {}

    if not counts:
        q_low = query.lower()
        src_root = repo_root / "src"
        scan_root = src_root if src_root.is_dir() else repo_root
        for dp, dns, fns in os.walk(scan_root):
            dns[:] = [d for d in dns if d not in IGNORED_DIRS]
            for fn in fns:
                if not fn.endswith((".py", ".ts", ".js", ".md", ".yaml", ".yml", ".sql")):
                    continue
                fp = Path(dp) / fn
                try:
                    txt = fp.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                c = txt.lower().count(q_low)
                if c > 0:
                    counts[fp.relative_to(repo_root).as_posix()] = c

    top_files = [fp for fp, _ in sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:top_k]]
    total_tok = 0
    combined: list[str] = []
    for fp in top_files:
        p = repo_root / fp
        if p.is_file():
            try:
                content = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            total_tok += count_tokens(content)
            combined.append(content)
    elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
    return {
        "files": top_files,
        "text": "\n".join(combined),
        "tokens": total_tok,
        "latency_ms": elapsed_ms,
    }


def _symbol_hits(gold_symbols: list[str], returned_symbols: list[str], text: str) -> float:
    if not gold_symbols:
        return 1.0
    hits = 0
    low_ret = {s.lower() for s in returned_symbols}
    for sym in gold_symbols:
        sym_low = sym.lower()
        if any(sym_low in r for r in low_ret) or re.search(rf"\b{re.escape(sym)}\b", text):
            hits += 1
    return hits / len(gold_symbols)


def _file_recall(gold_files: list[str], returned_files: list[str]) -> float:
    if not gold_files:
        return 1.0
    ret_set = set(returned_files[:5])
    return sum(1 for f in gold_files if f in ret_set) / len(gold_files)


def _eval_scorer(
    store: CodeGraphStore,
    repo_root: Path,
    tasks: list[dict[str, Any]],
    baselines: dict[str, dict[str, Any]],
    *,
    budget: int,
    scorer: Any,
) -> dict[str, Any]:
    g_frec: list[float] = []
    g_srec: list[float] = []
    g_tok: list[int] = []
    g_lat: list[float] = []
    b_tok: list[int] = []
    observed_backends: set[str] = set()

    for task in tasks:
        gold_files = list(task.get("gold_files") or [])
        gold_syms = list(task.get("gold_symbols") or [])
        b_tok.append(int(baselines[task["id"]]["tokens"]))

        res = get_scored_context(
            store,
            task["query"],
            repo_root=repo_root,
            max_tokens=budget,
            steps=6,
            scorer=scorer,
        )
        observed_backends.add(str(res.get("backend") or ""))

        sel_nodes = list(res.get("selected_nodes") or [])
        ordered_files: list[str] = []
        for nid in sel_nodes:
            if ":" in nid:
                parts = nid.split(":")
                if len(parts) >= 2 and "/" in parts[1]:
                    fp = parts[1]
                    if fp not in ordered_files:
                        ordered_files.append(fp)
        if not ordered_files:
            ordered_files = list(res.get("matched_files") or [])

        g_frec.append(_file_recall(gold_files, ordered_files))
        g_srec.append(_symbol_hits(gold_syms, sel_nodes[:10], str(res.get("context") or "")))
        g_tok.append(int(res.get("tokens_returned") or 0))
        g_lat.append(float(res.get("latency_ms") or 0.0))

    mean_b_tok = statistics.fmean(b_tok) if b_tok else 0.0
    mean_g_tok = statistics.fmean(g_tok) if g_tok else 0.0
    red_pct = ((mean_b_tok - mean_g_tok) / mean_b_tok * 100.0) if mean_b_tok > 0 else 0.0
    return {
        "backend": ",".join(sorted(b for b in observed_backends if b)) or "unknown",
        "file_recall_at_5": statistics.fmean(g_frec) if g_frec else 0.0,
        "symbol_recall_at_10": statistics.fmean(g_srec) if g_srec else 0.0,
        "mean_tokens": mean_g_tok,
        "token_reduction_pct": red_pct,
        "p50_ms": _percentile(g_lat, 50),
        "p95_ms": _percentile(g_lat, 95),
    }


def run_benchmark(
    repo_root: Path,
    dataset_path: Path,
    *,
    budgets: tuple[int, ...] = (2000, 4000, 8000),
    scorer_name: str = "all",
) -> dict[str, Any]:
    data = json.loads(dataset_path.read_text(encoding="utf-8"))
    tasks = list(data.get("tasks") or [])

    db_path = code_graph_db_path(repo_root)
    if not db_path.is_file():
        build_code_graph(repo_root, db_path=db_path, register=False, include_git_history=False)
    store = CodeGraphStore(db_path)

    mode = (scorer_name or "all").strip().lower()
    if mode not in {"all", "diffusion", "trm", "hybrid"}:
        raise ValueError(
            f"Unknown scorer mode: {scorer_name!r} "
            "(expected 'all', 'diffusion', 'trm', or 'hybrid')"
        )

    diffusion_scorer = DiffusionScorer() if mode in {"all", "diffusion"} else None
    trm_scorer = TRMScorer() if mode in {"all", "trm"} else None
    hybrid_scorer = HybridScorer() if mode in {"all", "hybrid"} else None

    baselines: dict[str, dict[str, Any]] = {}
    for task in tasks:
        baselines[task["id"]] = _baseline_grep_read(repo_root, task["query"], top_k=5)

    budget_rows: list[dict[str, Any]] = []
    for budget in budgets:
        b_frec: list[float] = []
        b_srec: list[float] = []
        b_tok: list[int] = []
        b_lat: list[float] = []
        for task in tasks:
            gold_files = list(task.get("gold_files") or [])
            gold_syms = list(task.get("gold_symbols") or [])
            base = baselines[task["id"]]
            b_frec.append(_file_recall(gold_files, base["files"]))
            b_srec.append(_symbol_hits(gold_syms, [], base["text"]))
            b_tok.append(int(base["tokens"]))
            b_lat.append(float(base["latency_ms"]))

        row: dict[str, Any] = {
            "budget": budget,
            "baseline": {
                "file_recall_at_5": statistics.fmean(b_frec) if b_frec else 0.0,
                "symbol_recall_at_10": statistics.fmean(b_srec) if b_srec else 0.0,
                "mean_tokens": statistics.fmean(b_tok) if b_tok else 0.0,
                "p50_ms": _percentile(b_lat, 50),
                "p95_ms": _percentile(b_lat, 95),
            },
            "buddhi": None,
            "trm": None,
            "hybrid": None,
        }
        if diffusion_scorer is not None:
            row["buddhi"] = _eval_scorer(
                store, repo_root, tasks, baselines, budget=budget, scorer=diffusion_scorer
            )
        if trm_scorer is not None:
            row["trm"] = _eval_scorer(
                store, repo_root, tasks, baselines, budget=budget, scorer=trm_scorer
            )
        if hybrid_scorer is not None:
            row["hybrid"] = _eval_scorer(
                store, repo_root, tasks, baselines, budget=budget, scorer=hybrid_scorer
            )
        budget_rows.append(row)

    return {
        "dataset": str(dataset_path.name),
        "task_count": len(tasks),
        "scorer": mode,
        "budgets": budget_rows,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run buddhi-cli retrieval benchmark")
    parser.add_argument("--repo", type=Path, default=Path("."), help="Repository root.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parent / "dataset.json",
        help="Path to evals/dataset.json.",
    )
    parser.add_argument(
        "--scorer",
        default="all",
        choices=("all", "hybrid", "diffusion", "trm"),
        help="Scorer mode to evaluate.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("BENCHMARK.md"),
        help="Markdown output path.",
    )
    args = parser.parse_args(argv)
    results = run_benchmark(args.repo.resolve(), args.dataset.resolve(), scorer_name=args.scorer)
    out = write_benchmark_report(results, args.output)
    print(f"Wrote benchmark report to {out} ({results['task_count']} tasks).")


if __name__ == "__main__":
    main()
