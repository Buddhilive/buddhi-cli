# Accessibility Decisions (`A11Y-DECISIONS.md`)

**Target Profile**: Standard (WCAG 2.2 AA / EN 301 549).

| Pattern | Decision | Rationale |
| --- | --- | --- |
| **Primary button foreground (`#e05d38`)** | Use dark text (`#0a0a0a`) on `--primary` (`#e05d38`) and define separate `--primary-text` for inline accent links/labels. | Preserves the exact `buddhi-ai` burnt-orange brand surface (`>=3:1` UI/focus ring) while remediating `#ffffff` on `#e05d38` (`3.63:1` FAIL -> `>=5.5:1` PASS). |
| **Destructive & light muted text** | Darken `--destructive` to `oklch(0.55 0.21 25.33)` and light `--muted-foreground` to `oklch(0.46 0.023 264.36)`. | Meets WCAG 1.4.3 (`>=4.5:1`) for normal text without altering hue identity. |
| **Token-streaming chat announcements** | Use `role="log"` with `aria-busy="true"` on the active turn and a standing `<div role="status" class="sr-only">` for coarse state transitions (`Generating response`, `Response ready`, `Approval required`). Never place `aria-live` on streaming tokens. | Prevents screen-reader chatter/interruption while keeping turn completion and approval requests accessible. |
| **Actionable toasts (`LkToaster`)** | Persist actionable toasts (e.g., sidecar restart, approval needed) until explicitly dismissed (SC 2.2.1); auto-dismiss only non-actionable status toasts. | Ensures users on assistive tech or slower reading speeds never lose critical actions. |
| **Approval modals (WebUI & TUI)** | Use `@angular/cdk/a11y` `FocusTrap` in `LkDialog`/`LkAlertDialog` (`Esc` denies/closes, focus restores) and Textual `ModalScreen` (`1`/`a`, `2`/`s`, `3`/`d`/`Esc`). | Guarantees keyboard-only task completion with zero keyboard traps. |
| **TUI status & focus (rebuilt layout)** | Pair icon + text for daemon and tool states (`● ready`, `◌ connecting`, `✕ error`, `✓ ok`, `⋯ running`, `✕ failed`, `⊘ denied`), remove overlapping `Header`/`Footer` in favor of a single-line `#status-bar` and `#key-hints` bar, and keep `$primary` focus borders on `#composer` and `.tool-card`. | Avoids colour-only status indicators (SC 1.4.1), keeps keyboard focus visible across all interactive widgets (SC 2.4.7), and guarantees zero overlapping regions at `80x24` and `120x40`. |
