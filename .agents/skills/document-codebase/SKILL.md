---
name: document-codebase
description: Generate or refresh OKF codebase documentation under .buddhi/docs/, using buddhi's code graph and RepoAgent-style bottom-up doc generation. Use when updating or creating codebase docs with /document-codebase.
version: 1.0.0
requires_agents: none
requires_skills: repoagent-doc-generation, okf-context
artifact_outputs: docs-plan, okf-docs
---

# /document-codebase

$ARGUMENTS

Generate or refresh this codebase's OKF documentation under `.buddhi/docs/`, using buddhi's code graph and bottom-up doc generation.

## Steps

1. Run `buddhi docs plan` in the project root. Run `buddhi init` instead if `.buddhi/` or `.agents/` do not exist yet. This command refreshes `.buddhi/docs-plan.json` against the current source tree.
2. Apply the `repoagent-doc-generation` skill: read the plan, process every entry with `needs_generation: true` in order, write each OKF concept doc, and update the affected `index.md` and `log.md` files.
3. Report a summary: how many entries appeared in the plan, how many stayed current, and how many you generated in this run.
