---
name: audit-performance
description: Audit and prioritize performance work through bounded-work and forward-progress checks. Use when finding performance issues, investigating freezes/500s/OOMs, reviewing retries or polling, or fixing simple performance bugs.
---

# Audit Performance

Find work that grows without a useful bound or repeats without progress. Produce an evidence-backed ledger or report, then choose the smallest fix that preserves recovery.

## Workflow

1. **Trace hot paths.** Find recurring syncs, polls, streams, retries, queues, scheduled jobs, filesystem walks, and request-time reads. Follow each through its production caller and ignore test-only paths.
2. **Compute amplification.** State the trigger and worst-case work in concrete units: rows, queries, pages, entries, bytes, jobs, retries, or full-file rewrites. Separate a bounded large constant from work that grows with history, tenants, paths, or outage duration.
3. **Check forward progress.** For every retry, fixed-prefix batch, cutoff, or poll, identify what changes before the next attempt. If nothing must change, it can loop or starve forever. Check that partial fixes do not merely delay the same work.
4. **Falsify severity.** Inspect existing caps, indexes, backoff, deadlines, healing owners, and caller frequency. Dismiss findings already bounded cheaply enough or continuously healing.
5. **Record before fixing.** If the project keeps a performance ledger, append every supported finding and key dismissal using its convention. Otherwise return a compact report with priority, trigger, impact, owner, acceptance seam, and evidence.
6. **Prioritize with the policy below.** If the user approves implementation, invoke the project test-writing workflow and prove the old behavior red at the outermost practical seam. Fix, review, and update the ledger or report with verification evidence.

## Priority Policy

Rank highest when the issue can cause a user-visible freeze, error, memory or disk growth, blocked requests, or data loss. Also rank highest for fleet-wide amplification or a poison item blocking later work.

Prefer low-risk fixes that bound work: stream pagewise, honor backpressure, coalesce schedules, isolate poison rows, skip no-ops, or end searches cleanly. Set a safety cap above legitimate large workloads, emit actionable telemetry when reached, and define what happens next.

Do not prioritize by scary-looking counts alone:

- Polling may continue forever when the polled state has a real recovery owner and can change. Fix states that can never heal, not timers that are merely long-lived.
- Cheap bounded database work is acceptable without production evidence. Do not build a projection, cache, cursor state machine, or alternate read model just to cut a modest fixed query count.
- Do not optimize information away when it may soon support product UI or behavior.

## Guardrails

- Preserve healing. A cache or no-op shortcut must keep cheap recovery signals and fall back to ordinary reconciliation on drift, uncertainty, restart, or prior failure.
- A recovery scan must finish or persist forward progress. For a local, prunable namespace, run one complete pass with a high pathology ceiling. For a huge namespace, persist a cursor and resume from there. Never restart the same partial prefix forever.
- Separate retryable failures from terminal ones. Never leave a permanent rejection at a queue head or fixed prefix forever.
- Bound both sides of a transport and every durable or in-memory queue. State the overflow behavior and never silently drop accepted durable data.
- Judge a cache, index, or delta protocol by its worst edit, not its average. Test insertions into long collections, distant edits, moves, and deletions. Assert bounded work alongside exact results.
- Check that a measured workload exercises the claimed path before trusting numbers, and measure the failure arm too.
- Isolate cost measurements from other work running in the process.
- Match compatibility work to the product lifecycle. In prelaunch code, prefer direct changes and avoid legacy branches or migrations unless persisted data requires them.
- Every new or changed limit must emit a log or metric with limit kind, configured bound, affected owner, and overload outcome.

## Done

The audit finishes when every finding has a production trigger, quantified amplification, priority rationale, acceptance seam, and recorded disposition. Every dismissed candidate must name its bound or healing mechanism. An implementation finishes only when its red/green proof shows bounded work **and** continued recovery.
