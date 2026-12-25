---
name: tokenwise
description: Recall trimmed command outputs, inspect token-saving metrics, and manage self-evolving TokenWise filter rules. Use when encountering a [tokenwise: id=...] marker or tuning output compression.
version: 2.0.0
---

# tokenwise

BuddhiAI automatically compresses verbose command outputs via `.agents/hooks/tokenwise_hook.py` and stores the full raw output in `.buddhi/tokenwise.db`.

## Recalling Full Output

When a command output includes a recall marker such as `[tokenwise: id=<blob_id> ...]`:

1. Prefer the MCP tool for targeted inspection:
   ```text
   tokenwise_recall(id="<blob_id>", query="<optional regex or substring>")
   ```
2. Or use the CLI:
   ```bash
   buddhi tokenwise recall <blob_id> --query "<pattern>"
   ```
3. Only recall the full blob when the trimmed summary omits a specific error line, stack trace, or value you need.

## Metrics & Rule Evolution

```bash
# Show cumulative and per-command token savings
buddhi tokenwise report
buddhi tokenwise report --days 7 --json

# Analyze logged outputs and activate validated learned rules
buddhi tokenwise evolve
buddhi tokenwise evolve --no-gemma

# Inspect, disable, or roll back learned rules
buddhi tokenwise rules list
buddhi tokenwise rules disable <rule_id>
buddhi tokenwise rules rollback <rule_id>
```

## Notes

- Keep verbose commands routed through `terminal-runner` so TokenWise can compress stdout/stderr before it enters the main context.
- TokenWise uses local heuristic compression by default and optionally uses a local LiteRT-LM / Gemma server for learned rule synthesis.
