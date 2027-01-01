# buddhi-cli v3.0 — Retrieval & Token-Reduction Benchmark

- **Dataset:** `dataset.json` (`25` tasks)
- **Scorer Backend:** `diffusion`
- **Baseline:** Ripgrep (or pure-Python fallback) + full-file read of top 5 matched files

## Summary by Token Budget

| Budget | Metric | Baseline (grep + full read) | `buddhi-cli` (`DiffusionScorer`) | `TRMScorer` (Phase 5) |
| ---: | :--- | ---: | ---: | ---: |
| 2000 | File Recall@5 | 0.827 | 0.920 | n/a (Phase 5) |
| 2000 | Symbol Recall@10 | 1.000 | 1.000 | n/a (Phase 5) |
| 2000 | Mean Tokens Used | 6090 | 1960 | n/a (Phase 5) |
| 2000 | Token Reduction % | 0.0% | **67.8%** | n/a (Phase 5) |
| 2000 | p50 Latency (ms) | 19.9 | 29.4 | n/a (Phase 5) |
| 2000 | p95 Latency (ms) | 23.7 | 41.6 | n/a (Phase 5) |
| 4000 | File Recall@5 | 0.827 | 0.920 | n/a (Phase 5) |
| 4000 | Symbol Recall@10 | 1.000 | 1.000 | n/a (Phase 5) |
| 4000 | Mean Tokens Used | 6090 | 3806 | n/a (Phase 5) |
| 4000 | Token Reduction % | 0.0% | **37.5%** | n/a (Phase 5) |
| 4000 | p50 Latency (ms) | 19.9 | 32.8 | n/a (Phase 5) |
| 4000 | p95 Latency (ms) | 23.7 | 40.1 | n/a (Phase 5) |
| 8000 | File Recall@5 | 0.827 | 0.920 | n/a (Phase 5) |
| 8000 | Symbol Recall@10 | 1.000 | 1.000 | n/a (Phase 5) |
| 8000 | Mean Tokens Used | 6090 | 7046 | n/a (Phase 5) |
| 8000 | Token Reduction % | 0.0% | **-15.7%** | n/a (Phase 5) |
| 8000 | p50 Latency (ms) | 19.9 | 36.8 | n/a (Phase 5) |
| 8000 | p95 Latency (ms) | 23.7 | 44.3 | n/a (Phase 5) |

## Reproducibility

```bash
python -m evals.retrieval --output BENCHMARK.md
```
