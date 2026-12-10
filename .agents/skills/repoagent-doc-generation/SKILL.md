---
name: repoagent-doc-generation
description: Generate or refresh per-symbol codebase documentation as Open Knowledge Format (OKF) markdown, in dependency order, using buddhi's code graph.
when_to_use: "When asked to document this codebase or update its docs, when .buddhi/docs-plan.json has entries with needs_generation true, or when /document-codebase is invoked."
allowed-tools: Read, Write, Bash, Glob, Grep
version: 1.0.0
---

# RepoAgent-style OKF doc generation

This project's structural truth comes from buddhi (`buddhi init` / `buddhi docs plan`), not from you re-deriving it. Write only the prose, in the order and with the context buddhi computes: AST-derived call graph -> bottom-up topological order -> per-symbol doc with caller/callee context.

## Steps

1. Ensure the plan is current: run `buddhi docs plan` (or `buddhi init` if `.agents/` or `.buddhi/` do not exist yet) in the project root. This writes `.buddhi/docs-plan.json`.
2. Read `.buddhi/docs-plan.json`. It holds a JSON array in dependency order (every `callees` entry appears earlier than its caller). Each entry holds:
   - `node_id`, `kind` (`module`/`class`/`function`/`method`), `name`, `qualified_name`
   - `file_path`, `start_line`, `end_line`, `snippet` (the source to document)
   - `content_hash` (hash of the current snippet)
   - `callers` / `callees` (`node_id` values of related symbols)
   - `doc_path` (where the OKF file belongs, relative to repo root)
   - `needs_generation` (`false` means a current doc already exists, so skip it)
3. Process entries **in array order**, skipping any with `needs_generation: false`. For each entry you process:
   - If `callees` already have docs on disk (check their `doc_path`), skim them for context.
   - Write the OKF file at `doc_path` using the schema below.
   - Never invent behavior absent from `snippet`. If `snippet` truncates or depends on outside logic, state that plainly instead of guessing.
4. After processing all pending entries, update the OKF index for every directory with a new or changed doc. Refresh that directory's `index.md` and append an entry to `.buddhi/docs/log.md`.

## OKF concept-doc schema

Write one file per `doc_path`. Frontmatter is YAML. Keep `content_hash` exact so the next planning run knows this doc is current.

```yaml
---
type: Function            # or Class / Module — from the plan entry's "kind"
title: <qualified_name>
description: <one sentence, plain language>
tags: [<language>, <file_path>]
status: stable
generated: { by: antigravity/<your-model-id>, at: <ISO8601 timestamp> }
sources:
  - id: src
    resource: <file_path>#L<start_line>-L<end_line>
    content_hash: <content_hash from the plan entry, unchanged>
---

# Summary
<what this symbol does and why it exists, in plain language>

# Signature
<the declared signature/interface>

# Relationships
Calls: <qualified names of callees, or "none">
Called by: <qualified names of callers, or "none">
```

Never add OKF Attested Computation fields (`runtime`, `parameters`, `executor`, `attester`), because those belong to data-pipeline computations rather than code docs.

## Index files (`index.md`)

Each directory under `.buddhi/docs/` holding concept docs needs an `index.md` (no frontmatter, except the bundle root may include `okf_version: "0.2"`) listing its concepts:

```markdown
* [<title>](<relative-url>) - <description>
```

## Log file (`.buddhi/docs/log.md`)

Put newest entries first, one heading per date:

```markdown
## 2026-08-22
**Update**: refreshed docs for 3 changed symbols in src/buddhi/graph/builder.py.
```
