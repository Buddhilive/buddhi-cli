---
name: agents-md
description: Inspect repository manifests, build tools, and agent workflows to generate or update a concise AGENTS.md (~12 lines) without overwriting custom sections. Use when creating or updating AGENTS.md, or when project build or test commands change.
---

# /agents-md

Create or update the repository's `AGENTS.md` file using real project manifests and evidence.

`AGENTS.md` gives coding agents operational context on environment setup, build, test, and lint commands, plus pointers to skills and docs. Research by the Agentic AI Foundation (July 2026) found that a concise `AGENTS.md` stops command failure loops. It cut diff sizes by 26%, wall clock time by 27%, and tokens by 25%.

Keep the top-level `AGENTS.md` concise (~12 lines). Place detailed runbooks in `.agents/skills/` and codebase architecture in `.agents/memory/`.

## Steps

1. **Inspect and Compute Diff**:
   Run the detection helper with `--diff` via `terminal-runner`:
   ```bash
   python .agents/skills/agents-md/scripts/detect_agents_md.py --diff
   ```
   Or inspect detected facts in JSON mode:
   ```bash
   python .agents/skills/agents-md/scripts/detect_agents_md.py --json
   ```

2. **Review Proposed Changes**:
   - Check that all detected commands (`install`, `build`, `test`, `lint`, `typecheck`) trace to actual manifests (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `Makefile`).
   - Check that the core block stays within ~12-15 lines.
   - If `AGENTS.md` already exists, check that the diff keeps all custom sections (such as `## Engineering Principles & Non-Negotiables`) byte-for-byte.

3. **Apply Changes**:
   After the user approves, apply the changes:
   ```bash
   python .agents/skills/agents-md/scripts/detect_agents_md.py --apply
   ```

4. **Principles Audit (Optional)**:
   If the user wants to audit principles in an existing `AGENTS.md` for long-term endurance, hand off to `/audit-agents`.
