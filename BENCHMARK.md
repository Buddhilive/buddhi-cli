# buddhi-cli v3.0 — Retrieval & Token-Reduction Benchmark

- **Dataset:** `dataset.json` (`25` tasks)
- **Evaluation Mode:** `all`
- **Baseline:** Ripgrep (or pure-Python fallback) + full-file read of top 5 matched files

## Summary by Token Budget

| Budget | Metric | Baseline (grep + full read) | `buddhi-cli` (`DiffusionScorer`) | `buddhi-cli` (`TRMScorer / buddhi-trm.onnx`) |
| ---: | :--- | ---: | ---: | ---: |
| 2000 | File Recall@5 | 0.827 | 0.920 | 0.880 |
| 2000 | Symbol Recall@10 | 1.000 | 1.000 | 0.960 |
| 2000 | Mean Tokens Used | 6407 | 1959 | 1947 |
| 2000 | Token Reduction % | 0.0% | **69.4%** | **69.6%** |
| 2000 | p50 Latency (ms) | 25.3 | 29.7 | 36.6 |
| 2000 | p95 Latency (ms) | 30.7 | 38.6 | 52.5 |
| 4000 | File Recall@5 | 0.827 | 0.920 | 0.880 |
| 4000 | Symbol Recall@10 | 1.000 | 1.000 | 1.000 |
| 4000 | Mean Tokens Used | 6407 | 3805 | 3814 |
| 4000 | Token Reduction % | 0.0% | **40.6%** | **40.5%** |
| 4000 | p50 Latency (ms) | 25.3 | 34.3 | 41.0 |
| 4000 | p95 Latency (ms) | 30.7 | 44.7 | 51.8 |
| 8000 | File Recall@5 | 0.827 | 0.920 | 0.880 |
| 8000 | Symbol Recall@10 | 1.000 | 1.000 | 1.000 |
| 8000 | Mean Tokens Used | 6407 | 7051 | 7160 |
| 8000 | Token Reduction % | 0.0% | **-10.1%** | **-11.8%** |
| 8000 | p50 Latency (ms) | 25.3 | 38.6 | 45.1 |
| 8000 | p95 Latency (ms) | 30.7 | 50.8 | 63.1 |

## Reproducibility

```bash
python -m evals.retrieval --output BENCHMARK.md
```
