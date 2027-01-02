# buddhi-cli v3.0 — Retrieval & Token-Reduction Benchmark

- **Dataset:** `dataset.json` (`25` tasks)
- **Evaluation Mode:** `all`
- **Baseline:** Ripgrep (or pure-Python fallback) + full-file read of top 5 matched files

## Summary by Token Budget

| Budget | Metric | Baseline (grep + full read) | `buddhi-cli` (`DiffusionScorer`) | `buddhi-cli` (`TRMScorer / buddhi-trm.onnx`) | `buddhi-cli` (`HybridScorer`) |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 2000 | File Recall@5 | 0.827 | 0.807 | 0.900 | 0.920 |
| 2000 | Symbol Recall@10 | 1.000 | 0.837 | 0.913 | 0.953 |
| 2000 | Mean Tokens Used | 6447 | 939 | 1613 | 1605 |
| 2000 | Token Reduction % | 0.0% | **85.4%** | **75.0%** | **75.1%** |
| 2000 | p50 Latency (ms) | 81.1 | 30.8 | 91.9 | 68.4 |
| 2000 | p95 Latency (ms) | 260.8 | 66.8 | 133.7 | 113.7 |
| 4000 | File Recall@5 | 0.827 | 0.807 | 0.900 | 0.920 |
| 4000 | Symbol Recall@10 | 1.000 | 0.837 | 0.940 | 0.953 |
| 4000 | Mean Tokens Used | 6447 | 1400 | 2897 | 2701 |
| 4000 | Token Reduction % | 0.0% | **78.3%** | **55.1%** | **58.1%** |
| 4000 | p50 Latency (ms) | 81.1 | 25.6 | 108.6 | 83.4 |
| 4000 | p95 Latency (ms) | 260.8 | 48.0 | 160.8 | 159.7 |
| 8000 | File Recall@5 | 0.827 | 0.807 | 0.900 | 0.920 |
| 8000 | Symbol Recall@10 | 1.000 | 0.837 | 0.927 | 0.953 |
| 8000 | Mean Tokens Used | 6447 | 1423 | 4770 | 4525 |
| 8000 | Token Reduction % | 0.0% | **77.9%** | **26.0%** | **29.8%** |
| 8000 | p50 Latency (ms) | 81.1 | 32.8 | 92.4 | 78.5 |
| 8000 | p95 Latency (ms) | 260.8 | 48.5 | 127.2 | 119.5 |

## Reproducibility

```bash
python -m evals.retrieval --output BENCHMARK.md
```
