# Accessibility Decisions (`web-ui`)

> Versioned record of non-derivable accessibility choices for the BuddhiAI CLI 2.0 Angular 22 shell.

## Decision 1 — Compliance Profile: Standard (WCAG 2.2 AA)
- **Context:** Developer-facing local-first coding workspace (`web-ui/`).
- **Choice:** **Standard (AA)** (WCAG 2.2 AA / EN 301 549).
- **Rationale:** Matches repository `a11y` rule default; enforces `>= 4.5:1` text contrast, `>= 3.0:1` UI/focus contrast, semantic landmarks, and full keyboard operability without imposing AAA constraints before full `DESIGN.md` tokens are defined.

## Decision 2 — Phase 1 Shell Palette Before `DESIGN.md`
- **Context:** `DESIGN.md` does not yet exist in the repository; Phase 1 delivers a minimal buildable shell.
- **Choice:** Use explicit light-surface high-contrast CSS custom properties (`--shell-bg: #ffffff`, `--shell-fg: #111827`, `--shell-muted: #4b5563`, `--shell-accent: #1d4ed8`) while keeping `angular.lk` Tailwind v4 variables intact.
- **Measured contrast (`buddhi scripts contrast --profile standard`):**
  - `#111827` on `#ffffff`: `17.74:1` (PASS)
  - `#4b5563` on `#ffffff`: `7.56:1` (PASS)
  - `#1d4ed8` on `#ffffff`: `6.70:1` (PASS)
- **Follow-up:** Run `/design-md` ahead of Phase 4 feature views to codify full light/dark tokens.

## Decision 3 — Skip Link + Single Landmark Shell
- **Context:** Phase 1 renders a single placeholder shell view.
- **Choice:** Render a keyboard-revealed skip link (`<a class="skip-link" href="#main-content">`), `<header>`, `<nav aria-label="Primary">`, `<main id="main-content" tabindex="-1">` with a single `<h1>`, and `<footer>`.
- **Rationale:** Ensures keyboard users bypass navigation immediately and establishes a valid landmark tree without redundant ARIA roles (`aria-soup`).
