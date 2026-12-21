# Accessibility Decisions (`web-ui`)

> Versioned record of non-derivable accessibility choices for the BuddhiAI CLI 2.0 Angular 22 client.

## Decision 1 — Compliance Profile: Standard (WCAG 2.2 AA)
- **Context:** Developer-facing local-first coding workspace (`web-ui/`).
- **Choice:** **Standard (AA)** (WCAG 2.2 AA / EN 301 549).
- **Rationale:** Matches repository `a11y` rule default; enforces `>= 4.5:1` normal text contrast, `>= 3.0:1` UI/focus contrast, semantic landmarks, and full keyboard operability.

## Decision 2 — `DESIGN.md` `oklch` Theme & `--primary` / `--muted-foreground` Contrast Adjustments
- **Supersedes:** Phase 1 light-only placeholder palette (`--shell-*`).
- **Context:** Phase 4 adopts the `oklch` light/dark palette and Geist typography from `buddhi-ai` while enforcing WCAG 2.2 AA `4.5:1` text contrast.
- **Choice:**
  1. Keep brand orange `--primary: oklch(0.6397 0.1720 36.4421)` (`#e05d38`) and switch `--primary-foreground` to dark ink `oklch(0.145 0 0)` (`#0a0a0a`). White `#ffffff` on `#e05d38` measures `3.63:1` (FAIL); `#0a0a0a` on `#e05d38` measures **`5.46:1` (PASS)**.
  2. Darken light-mode `--muted-foreground` from `oklch(0.5510 0.0234 264.3637)` (`4.04:1` on `#e8ebed`, FAIL) to `oklch(0.45 0.0234 264.3637)` (`#4f5563`, **`6.24:1` PASS** on `#e8ebed` and `7.46:1` on `#ffffff`).
- **Reference:** Full token matrix documented in repository root `DESIGN.md`.

## Decision 3 — Skip Link, Landmarks & SPA Route Focus Handoff
- **Context:** Multi-route Angular shell (`/`, `/explorer`, `/tasks`) with collapsible sidebar.
- **Choice:** Render a keyboard-revealed skip link (`<a class="skip-link" href="#main-content">`), collapsible `<nav aria-label="Primary">` (`<ul>/<li>`, `aria-current="page"`), `<header>` with `<nav aria-label="Breadcrumb">`, and `<main id="main-content" tabindex="-1">` with a single `<h1>` per route. On `NavigationEnd`, update document title via Angular `TitleStrategy` and shift focus to `#main-content`.
- **Rationale:** Preserves keyboard navigation efficiency and ensures screen readers announce route transitions without redundant ARIA roles.

## Decision 4 — Live Regions & Explicit UI States
- **Context:** Daemon WebSocket streams live connection changes, context pressure alerts, and task verification results.
- **Choice:** Keep a single standing `role="status"` region in the shell for polite connection/load announcements, use `role="alert"` (without stacking `aria-live`) solely for the Daemon-Disconnected/Error banner, set `aria-busy="true"` on skeleton containers with `aria-hidden="true"` shapes, and encode every status badge and 8K gauge state with **color + icon + text**.
- **Rationale:** Prevents screen-reader chatter while ensuring disconnected and escalated states are surfaced immediately.
