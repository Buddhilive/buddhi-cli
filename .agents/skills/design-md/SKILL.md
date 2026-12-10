---
name: design-md
description: Inspect stylesheets, Tailwind configs, and design tokens to create or update a two-layer DESIGN.md file and check WCAG 2.2 AA contrast. Use when auditing or updating the project design system.
---

# /design-md

Create or update the repository's `DESIGN.md` spec using real project stylesheets, Tailwind configs, and token files.

The `DESIGN.md` format (introduced by Google in 2026) uses two layers:
1. **Machine-Readable Design Tokens (YAML Frontmatter)**: deterministic tokens for `colors`, `typography`, `spacing`, `rounded`, and `elevation`.
2. **Human-Readable Design Rationale (Markdown Body)**: prose explaining the *why* and setting a clear mental model across 8 canonical sections:
   - `## Overview`: aesthetic direction prose (for example, *"A graduate-level computer science lecture handout in the tradition of an old established university"*) plus core visual principles.
   - `## Colors`: semantic role definitions and contrast rules.
   - `## Typography`: type hierarchy, weights, and line-length limits (`65ch`).
   - `## Layout`: grid scale and container boundaries.
   - `## Elevation & Depth`: architectural layering and crisp borders over blurry shadows.
   - `## Shapes`: consistent corner geometry.
   - `## Components`: rules for Buttons, Cards, Inputs, and Modals with unbroken `:focus-visible` states.
   - `## Do's and Don'ts`: positive and negative rules preventing visual drift.

## Steps

1. **Inspect and Compute Diff**:
   Run the detection helper with `--diff` via `terminal-runner`:
   ```bash
   python .agents/skills/design-md/scripts/detect_design_md.py --diff
   ```
   Or inspect detected tokens and facts in JSON mode:
   ```bash
   python .agents/skills/design-md/scripts/detect_design_md.py --json
   ```

2. **Review Proposed Design Tokens & Aesthetic Prose**:
   - Check that extracted tokens match actual stylesheets (`globals.css`, `tailwind.config.*`, `tokens.json`).
   - To set a specific brand vibe or aesthetic metaphor, pass `--aesthetic`:
     ```bash
     python .agents/skills/design-md/scripts/detect_design_md.py --diff --aesthetic "A graduate-level computer science lecture handout in the tradition of an old established university: restrained, typographic, high-contrast, editorial."
     ```
   - If `DESIGN.md` already exists, check that the diff keeps all custom prose in `## Overview`, `## Components`, `## Do's and Don'ts`, and custom sections (such as `## Brand Voice`) byte-for-byte.

3. **Apply Changes**:
   After checking the diff, apply changes to create or update `DESIGN.md`:
   ```bash
   python .agents/skills/design-md/scripts/detect_design_md.py --apply
   ```

4. **Check WCAG 2.2 AA Contrast & Structure**:
   Run the built-in linter to check canonical sections and test semantic foreground/background token pairs:
   ```bash
   python .agents/skills/design-md/scripts/detect_design_md.py --lint
   ```
   Consult [references/design-md-spec.md](./references/design-md-spec.md) for token schema and aesthetic archetype details.
