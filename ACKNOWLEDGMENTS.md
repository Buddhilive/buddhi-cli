# Acknowledgments

`buddhi-cli` incorporates concepts, skills, rules, specifications, and contrast-checking logic adapted from the following open-source projects and architectural standards:

## Google Labs / Google Stitch DESIGN.md Specification

- **Specification**: [https://stitch.withgoogle.com/docs/design-md/specification](https://stitch.withgoogle.com/docs/design-md/specification)
- **Repository**: [https://github.com/google-labs-code/design.md](https://github.com/google-labs-code/design.md)
- **Author / Organization**: Google Labs / Google Stitch Team
- **License**: Apache License 2.0

### Description & Adapted Components

`DESIGN.md` is an open-source design system specification introduced by Google in 2026 to eliminate stateless visual drift across AI coding agent sessions. `buddhi-cli` adapts the specification into the `/design-md` agent skill and `src/buddhi/skills/design_md/` engine:
- **Two-Layer Architecture**: Machine-readable design tokens in YAML frontmatter (`colors`, `typography`, `spacing`, `rounded`, `elevation`) paired with human-readable design rationale across 8 canonical sections (`Overview`, `Colors`, `Typography`, `Layout`, `Elevation & Depth`, `Shapes`, `Components`, `Do's and Don'ts`).
- **Vivid Aesthetic Direction**: Prioritizes memorable, evocative aesthetic direction prose in `## Overview` as the primary mental model for coding agents.
- **Automated Verification**: Integrates WCAG 2.2 AA contrast ratio checking for semantic token pairs with `buddhi.scripts.contrast`.

---

## Agentic AI Foundation (AAIF) & AGENTS.md

- **Benchmark Study**: [https://aaif.io/blog/measuring-agents-md-what-five-runs-show-that-one-doesn-t](https://aaif.io/blog/measuring-agents-md-what-five-runs-show-that-one-doesn-t)
- **Organization**: Agentic AI Foundation (AAIF)
- **Year**: 2026

### Description & Adapted Principles

The Agentic AI Foundation (AAIF) published benchmark research in July 2026 measuring the empirical impact of repo-level `AGENTS.md` files across agent runs. Key findings demonstrated that concise `AGENTS.md` files eliminate catastrophic agent command trial-and-error loops, achieving:
- 26% reduction in diff size
- 27% reduction in wall clock time
- 25% reduction in token consumption
- Essential brevity guideline: bounding the core file to ~12 lines to prevent agent context bloat.

`buddhi-cli` implements these empirical principles in the `/agents-md` skill (`src/buddhi/skills/agents_md/`), generating a strict ~12-15 line core operational block and pointing to `.agents/skills/` and `.buddhi/docs/` for granular guidance.

---

## Google Antigravity Customization Architecture

- **Skills Documentation**: [https://antigravity.google/docs/skills/](https://antigravity.google/docs/skills/)
- **Rules Documentation**: [https://antigravity.google/docs/rules/](https://antigravity.google/docs/rules/)
- **Author / Organization**: Google DeepMind / Google Antigravity Team

### Description & Adapted Components

The `/agents-md` skill and generated files adhere to the Google Antigravity Customization System standards:
- **Hierarchical Rules (`AGENTS.md`)**: Structured as plain markdown (no frontmatter) discovered hierarchically and capped safely below Antigravity's 24 KB per-file limit and 20,000-token rules budget (`defaultRulesBudget`).
- **On-Demand Skills (`.agents/skills/agents-md/`)**: Standard YAML frontmatter (`name: agents-md`, description), progressive disclosure, and cross-platform Python helper scripts (`scripts/detect_agents_md.py`).

---

## AutoHarness

- **Repository**: [https://github.com/tigerless-labs/autoharness](https://github.com/tigerless-labs/autoharness)
- **Author**: Ryan / Tigerless Labs
- **License**: MIT License

### Description & Adapted Components

`autoharness` is a self-learning skill layer for AI coding agents that distills procedural knowledge from session episodes, merges overlapping skills, and prunes unused skills with usage-driven graduation. `buddhi-cli` adapts the `autoharness` architecture for Google Antigravity and Spec-Driven Development (SDD):
- **Core Architecture (`src/buddhi/scripts/autoharness/`)**: Deterministic 6-gate admission validator, regex secrets & PII redaction engine with Luhn checksum validation, static AST threat scanner across 6 threat families, cross-platform file locking (`msvcrt`/`fcntl`), atomic file writing, and append-only `.ledger.jsonl` provenance.
- **Sidecar Ownership Protection (`.sidecar.json`)**: Enforcing strict ownership isolation (`created_by: "agent"`) so agent-learning pipelines can never mutate, patch, or delete native harness or human-crafted skills.
- **Probation & Graduation Engine**: Tenure tracking, usage rate graduation, and capacity eviction archiving stale skills to `.agents/skills/.archive/`.
- **FastMCP Tool (`stage_skill`)**: Tool-based intent staging on `buddhi-mcp` with immediate parameter and structure validation.
- **Antigravity Customizations**: Interactive `/learn` skill (`.agents/skills/learn/` with `references/format_spec.md`), always-on rule (`.agents/rules/autoharness.md`), read-only subagents (`.agents/agents/reflector.md` and `curator.md`), and fail-open lifecycle hook (`.agents/hooks/autoharness_hook.py` registered in `hooks.json`).
- **CLI Subcommand Group (`buddhi scripts autoharness`)**: Providing `stage`, `promote`, `validate`, `status`, `capture`, `curate`, `check-links`, and `--selftest`.

We express our gratitude to Ryan and Tigerless Labs for authoring and sharing the `autoharness` project.

---

### Upstream MIT License (`autoharness`)

```text
MIT License

Copyright (c) 2026 ryan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## Claude Code Memory

- **Documentation**: [https://code.claude.com/docs/en/memory](https://code.claude.com/docs/en/memory)
- **Author**: Anthropic

### Description & Adapted Components

Claude Code provides architectural standards for hierarchical, budget-bounded agent memory. `buddhi-cli` adapts these memory patterns into the Google Antigravity harness:
- **Index Budget Enforcement**: Capping the primary memory entrypoint (`MEMORY.md`) to 200 lines / 25 KB with compaction and demotion into topic indexes to prevent LLM context saturation.
- **Hierarchical Scopes**: Distinguishing project-shared (`.agents/memory/`), local gitignored (`.agents/memory.local/`), cross-project user preferences (`~/.buddhi/memory/`), and subagent memory (`.agents/agent-memory/<agent>/`).
- **Path-Scoped Activation & Import Expansion**: Using glob patterns (`paths: [...]`) to match memories against active files and expanding inline `@path` references up to 5 hops with cycle detection and directory sandboxing.
- **Agent Memory Frontmatter**: Equipping specialist subagents with persistent domain memory.

We express our gratitude to Anthropic and the Claude Code team for publishing their memory architecture standards.

---

## Google Open Knowledge Format (OKF)

- **Repository**: [https://github.com/GoogleCloudPlatform/open-knowledge-format](https://github.com/GoogleCloudPlatform/open-knowledge-format)
- **Author**: Google Cloud Platform
- **License**: Apache License 2.0

### Description & Adapted Components

The Open Knowledge Format (OKF) specifies portable, machine-readable knowledge bundles of Markdown files with structured YAML frontmatter. `buddhi-cli` adapts OKF across both codebase documentation (`.buddhi/docs/`) and project memory concepts (`.agents/memory/`):
- **Codebase Documentation & Live Site (`.buddhi/docs/` & `buddhi docs`)**: Structured OKF concept documents for modules, classes, functions/methods, Leiden communities, god nodes, and architecture reports, compiled into a browsable static documentation site via Pelican's custom `OKFMarkdownReader`.
- **Concept Frontmatter Schema**: Standardized YAML frontmatter (`id`, `kind`, `title`, `summary`, `status`, `confidence`, `paths`, `tags`, `sources`, `relations`).
- **Source Code Provenance & Staleness**: Anchoring memories to source code line ranges (`resource#L10-L40`) and tracking staleness via SHA-256 `content_hash` comparison.
- **Bundle Topology**: Directory structures with topic `index.md` files, a chronological mutation `log.md`, and an entrypoint `MEMORY.md` declaring `okf_version: "0.2"`.

We express our gratitude to the Google Cloud Platform team and contributors for the Open Knowledge Format specification.

---

## Pelican Static Site Generator

- **Documentation**: [https://docs.getpelican.com/en/latest/index.html](https://docs.getpelican.com/en/latest/index.html)
- **Repository**: [https://github.com/getpelican/pelican](https://github.com/getpelican/pelican)
- **Author**: Justin Mayer and the Pelican contributors
- **License**: AGPL-3.0 / MIT (used as an unmodified library dependency via Python API)

### Description & Integration

Pelican is a Python-based static site generator powered by Jinja2 templates and `python-markdown`. `buddhi-cli` integrates Pelican as the static site compilation and live-reloading server engine for `buddhi docs`:
- **Programmatic Site Generation (`pelican.Pelican` & `pelican.settings.read_settings`)**: Compiles `.buddhi/docs/` into `.buddhi/site/` without requiring external configuration files in the user's project root.
- **Custom `OKFMarkdownReader` (`pelican.readers.BaseReader`)**: Bridges Google Open Knowledge Format (OKF) YAML frontmatter (`sources`, `relations`, `generated`, `status`, `confidence`) into Pelican `Page` metadata and Jinja2 template context.
- **Live Server & Watcher (`buddhi docs` / `buddhi docs serve`)**: Uses Pelican's HTTP server and auto-reload pipeline to serve live codebase documentation locally.

We express our gratitude to Justin Mayer and the Pelican community for building and maintaining Pelican.

---

## RepoAgent

- **Paper**: [https://arxiv.org/abs/2402.16667](https://arxiv.org/abs/2402.16667)
- **Repository**: [https://github.com/OpenBMB/RepoAgent](https://github.com/OpenBMB/RepoAgent)
- **Authors**: OpenBMB / Tsinghua University

### Description & Adapted Components

`RepoAgent` introduces an LLM-powered, dependency-aware repository documentation methodology using AST call graphs. `buddhi-cli` adapts RepoAgent's bottom-up topological ordering (`topological_doc_order`) so callees and class members are documented before callers and containers, combined with SHA-256 snippet hashing (`content_hash`) for incremental staleness detection in `.buddhi/docs-plan.json`.

We express our gratitude to the RepoAgent authors for their research on dependency-aware codebase documentation.

---

## anti-slop

- **Repository**: [https://github.com/miqdadbadjuber/anti-slop](https://github.com/miqdadbadjuber/anti-slop)
- **Author**: Miqdad Badjuber
- **License**: MIT License

### Description & Adapted Components

The `anti-slop` filter prevents AI coding agents from generating generic, low-effort UI designs, marketing prose, and unnecessary code comments. `buddhi-cli` adapts the `anti-slop` suite into the Google Antigravity harness conventions:
- **Skills**: Six specialized skills scaffolded during `buddhi init` (`antislop`, `antislop-ui`, `antislop-copywriting`, `antislop-human`, `antislop-layoutmobile`, `antislop-code`).
- **Rules**: An always-on Antigravity routing rule (`.agents/rules/antislop.md`).
- **CLI Scripts**: Standalone Python ports of the WCAG 2.x contrast verification script (`buddhi scripts contrast`) and the global mode configuration utility (`buddhi scripts antislop-mode`).
- **MCP Tool**: The `check_contrast` tool integrated into the Buddhi MCP server.

We express our gratitude to Miqdad Badjuber and contributors for creating and sharing the `anti-slop` project.

---

### Upstream MIT License (`anti-slop`)

```text
MIT License

Copyright (c) 2026 Miqdad Badjuber (antislop)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## A11Y.md

- **Repository**: [https://github.com/fecarrico/A11Y.md](https://github.com/fecarrico/A11Y.md)
- **Author**: Felipe A. Carriço (`fecarrico`)
- **License**: MIT License

### Description & Adapted Components

`A11Y.md` is an accessibility framework and instruction standard for AI coding assistants, treating accessibility as an invariant rather than a post-hoc audit. `buddhi-cli` adapts the `A11Y.md` system into the Google Antigravity harness and Spec-Driven Development (SDD) workflow:
- **`a11y` Skill & Pattern Guides**: Specialized Antigravity skill (`.agents/skills/a11y/`) packaging 31 modular pattern guides (`guide-*.md`) covering interactive elements, forms, dialogs, media, navigation, and touch targets with lazy-loading index to maintain token economy.
- **Always-on Rule**: `.agents/rules/a11y.md` enforcing WCAG 2.2 AA / EN 301 549 standards, semantic HTML over ARIA recreation, and pattern memory lookups.
- **Governance Artifacts & Templates**: Scaffolding templates for release evidence (`REPORT.md`), unresolvable technical exceptions (`EXCEPTIONS.md`), cross-turn pattern memory (`A11Y-DECISIONS.md`), and public accessibility statements (`ACCESSIBILITY.md`).
- **Deterministic Static Gate**: Pure Python 3.10+ stdlib modular package (`src/buddhi/scripts/verify_a11y/`) and CLI command (`buddhi scripts verify-a11y`) auditing 11 source anti-patterns, release evidence completeness, contrast evidence math, and verification independence.
- **Enhanced Contrast Engine**: Extended `buddhi scripts contrast` supporting multi-pair evaluation (`--bg`, `--fg`), strictness profiles (`standard`, `shield`, `launchpad`), alpha compositing over page background, and CSS stylesheet triage (`--css`).
- **FastMCP Tools**: Registered `verify_a11y` and enhanced `check_contrast` tools on the Buddhi MCP server for agent invocation.
- **SDD Memory Promotion**: Automatic extraction of `A11Y-DECISIONS.md` pattern choices into durable OKF concept nodes (`mem-decision-a11y-*`) during `/close-spec` and `buddhi memory sdd-promote`.

We express our gratitude to Felipe A. Carriço and contributors for authoring and sharing the `A11Y.md` specification and tools.

---

### Upstream MIT License (`A11Y.md`)

```text
MIT License

Copyright (c) 2026 fecarrico

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## skills (`dzhng/skills`)

- **Repository**: [https://github.com/dzhng/skills](https://github.com/dzhng/skills)
- **Author**: David Zhang
- **License**: MIT License

### Description & Adapted Components

The `dzhng/skills` project provides reusable agent skills for AI coding agents functioning as autonomous software factories. `buddhi-cli` adapts these skills into Google Antigravity harness conventions, grounding them in the code graph and complementing the Spec-Driven Development (SDD) workflow:
- **SDD-Complementary Skills**: 23 specialized agent skills scaffolded during `buddhi init`:
  - *Discovery & Research*: `explore-unknowns` (4-quadrant unknown walk), `auto-research` (progressive hypothesis testing).
  - *Implementation, Refactoring & Testing*: `refactor-clean` (clean structural refactoring), `write-tests` (tracer-bullet test authoring), `audit-tests` (test boundary mapping), `audit-performance` (runtime efficiency checks), `ratchet-files` (source file size ratchet), `write-docs` (markdown documentation principles), `marketing-pages` (marketing site architecture).
  - *Review, Decision Audit & Spec Lifecycle*: `code-review` (26-point engineering review), `review` (sequenced closeout pass), `audit-choices` (recording unprompted agent architectural choices into `.buddhi/specs/<branch>/choices.md`), `handoff-spec` (in-flight session handoffs), `close-spec` (spec archiving into `.buddhi/specs/done/<branch>/`), `eli5` (plain-language spec/diff explanations), `retro` (session retrospectives).
  - *Visual Review*: `design-with-images` (visual concept generation via Antigravity `image-generator`), `compare-screenshots` (objective pixel/edge/scene diffing), `screenshot-critique` (unprimed subagent visual checks), `preview-shots` (cross-platform image viewing).
  - *Authoring*: `write-skills` (skill authoring rulebook), `eval-skills` (subagent skill evaluation), `audit-agents` (AGENTS.md longevity audit).
- **CLI Scripts**: Pure Python 3.10+ stdlib utilities integrated under `buddhi scripts`:
  - `buddhi scripts check-file-size`: Git-tracked source file token ratchet (default 8,000 tokens / 32 KB).
  - `buddhi scripts visual-parity-diff`: Pure Python PNG codec, solo scene metrics, and pair diffing.
  - `buddhi scripts receipts`: Deterministic critique report claim verifier and SHA-256 artifact validator.

### Sub-Attributions & Gratitude

We express our gratitude to David Zhang and upstream contributors:
- **Matt Pocock**: For the `retro` skill (MIT License, Copyright (c) 2026 Matt Pocock) and the "fog of war" / "discovering the map" concepts.
- **Thariq**: For the "fog of war" and "discovering the map" concepts that helped shape iterative agent specification and slicing.

---

### Upstream MIT License (`dzhng/skills`)

```text
MIT License

Copyright (c) 2026 David Zhang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Graphify

- **Repository**: [https://github.com/Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify)
- **Author**: Safi Shamsi
- **License**: Apache License 2.0 (with portions under MIT License)

### Description & Adapted Components

`Graphify` converts complex software repositories into queryable knowledge graphs with topological analysis, Leiden community clustering, and agent tools. `buddhi-cli` adapts the following architectural concepts natively on its SQLite (`tree-graph.db`) + `igraph` + FastMCP stack:
- **Project-Wide Symbol Resolution & Confidence Tiers**: Categorizing edge provenance into discrete confidence tiers (`EXTRACTED`, `INFERRED`, `AMBIGUOUS`) with relationship contexts (`call`, `import`, `inherit`, `type_ref`).
- **Topological Analysis & Diagnostics**: Algorithmic ranking of architectural `god_nodes`, `surprising_connections`, diagnostic review questions, import cycle detection, and shortest relational paths with candidate symbol disambiguation.
- **Blast Radius Analysis**: Evaluating transitive callers, affected communities, and impacted hubs across working trees and git diff revisions.
- **Token-Efficient Retrieval**: Hub-blocked traversal (preventing high-degree utility hubs from exploding neighborhood bounds) and IDF-weighted multi-field anchor scoring.
- **Hook-Based Context Injection**: Sub-50ms non-blocking context injection for agent file-reads and session staleness checks.
- **Graph-Grounded Documentation Wiki & Architecture Reports**: Generating agent-crawlable and human-navigable community hubs (`communities/<slug>.md`), god-node articles (`god-nodes/<slug>.md`), and structural audit reports (`architecture-report.md`) with two-pass Windows `MAX_PATH`-safe slugging, case-insensitive deduplication, atomic writes (`write_text_atomic_if_changed`), and orphan sweeping (inspired by `graphify/wiki.py` and `graphify/report.py`).

We express our gratitude to Safi Shamsi and the Graphify contributors for sharing their knowledge-graph architecture.

---

## TokenWise

- **Repository**: [https://github.com/HKUDS/TokenWise](https://github.com/HKUDS/TokenWise)
- **Author / Organization**: HKUDS / TokenWise contributors
- **License**: MIT License

### Description & Adapted Components

`TokenWise` is a self-evolving context economy toolkit for coding agents providing deterministic, recoverable tool output filtering, repeat-read deduplication, and token savings reporting. `buddhi-cli` adapts these concepts into pure Python (`src/buddhi/tokenwise/`) integrated with Google Antigravity `PostToolUse` and `Stop` hooks and optional local Gemma 4 (`litert-lm serve`) summarization:
- **Deterministic Filtering & Error Protection (`filters.py`)**: ANSI/progress cleanup, duplicate collapsing, command signature normalization, specialized filters (`git status/diff/log`, test runners, linters, JSON compaction, path lists), and guaranteed preservation of error/failure lines during truncation.
- **Weighted Token Estimation (`tokens.py`)**: `tiktoken` (`o200k_base`) when available, falling back to TokenWise's ASCII/non-ASCII/CJK/emoji/box-drawing weighted estimator.
- **Repeat-Read Deduplication (`engine.py`, `store.py`)**: Per-session tracking of unchanged file reads returning a compact one-line note on first repeat and full text on subsequent rereads.
- **Recoverable Recall (`store.py`, `buddhi tokenwise recall`, `tokenwise_recall` MCP tool)**: Stores full original outputs in `<repo>/.buddhi/tokenwise.db` referenced by the compact savings card (`[tokenwise: -XX%, raw->out tok, recall <id>]`).
- **Self-Evolving Learned Filters (`evolve.py`)**: Proposes regex drop/keep rules from repeated large, poorly reduced outputs (using Gemma 4 when available, heuristic boilerplate clustering otherwise), validates 100% error preservation against stored samples, and auto-activates versioned rules with disable/rollback support.
- **Savings Reporting & Metrics (`report.py`)**: Terminal and JSON reports via `buddhi tokenwise report`, plus best-effort mirroring into Buddhi's DuckDB metrics store.

We express our gratitude to HKUDS and the TokenWise contributors for authoring and sharing `TokenWise`.

---

### Upstream MIT License (`TokenWise`)

```text
MIT License

Copyright (c) 2024-2026 TokenWise contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
