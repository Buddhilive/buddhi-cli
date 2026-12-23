# Accessibility Verification Report (`web-ui`)

**Feature**: `webui-redesign-angular-lk`
**Standard version**: `2.5.0`
**Compliance Status**: Partial (automated checks green; full human/screen-reader walkthrough pending)
**Verification Independence**: `fresh-context` check pending release gate
**Static gate (verify-a11y.py)**: PASS (0 error(s), 18 warning(s) from upstream angular.lk `outline-none` paired with `focus-visible:ring-2`) — run on: 2026-12-24
**Updated**: 2026-12-24

## Contrast Evidence (Text Pairs, WCAG 1.4.3 — 4.5:1 Floor)

| Token Pair | Foreground | Background | Ratio | Mode | Status |
| --- | --- | --- | --- | --- | --- |
| Body text | `#333333` | `#e8ebed` | `10.55:1` | Light | PASS |
| Body text | `#e5e5e5` | `#1c2433` | `12.35:1` | Dark | PASS |
| Card text | `#e5e5e5` | `#2a3040` | `10.45:1` | Dark | PASS |
| Accent text | `#1e3a8a` | `#d6e4f0` | `8.00:1` | Light | PASS |
| Accent text | `#bfdbfe` | `#2a3656` | `8.39:1` | Dark | PASS |
| Primary button | `#0a0a0a` | `#e05d38` | `5.46:1` | Both | PASS |

*Non-text UI focus ring (WCAG 1.4.11 — 3:1 floor)*: `--ring` (`#e05d38`) achieves `3.03:1` against `#e8ebed` (light) and `4.29:1` against `#1c2433` (dark).

## 3. Automated Checkpoints & Guide Coverage

- `guide-buttons`: Native `<button type="button">` via `LkButton` with dynamic `aria-label` and `focus-visible:ring-2`.
- `guide-navigation`: Skip link (`#main-content`), `<nav aria-label="Primary navigation">`, `<ul>`/`<li>` list, `ariaCurrentWhenActive="page"`, `<main tabindex="-1">`, `<lk-breadcrumb>`, and collapsible `<lk-sidebar>`.
- `guide-toasts-notifications`: Standing `<div role="status" aria-live="polite" class="sr-only">` region for coarse state transitions plus `<lk-toaster />` (no `aria-live` on streaming tokens).
- `guide-modals`: Native `<dialog aria-modal="true">` in `LkDialog` / `LkAlertDialog` (`showModal()`, Escape close, focus restore, `aria-labelledby`, no redundant `role="dialog"`).
- `guide-forms`: Explicit `<label for="...">` bindings (including `sr-only` labels for compact composer/inline forms) across Chat, Goals, Workflows, Automations, History, and Settings.
- `guide-form-controls`: Native `<input type="checkbox">` and `<select>` with explicit labels.
- `guide-loading-skeleton`: Active streaming assistant turns expose `aria-busy="true"` alongside a keyboard-reachable Stop generating button.
- `guide-tabs-accordion`: `LkTabs` (`tablist`/`tab`/`tabpanel`) and `LkCollapsible` used across Chat (`Chat`/`Trace`), Review Inspector (`Changes`/`Files`/`Terminal`/`Context`), Customizations, and Approvals.
- `guide-tooltips-popovers`: `LkTooltip` (collapsed sidebar icon tooltips) and `LkDropdownMenu` (theme toggle, thread actions, model selector, footer menu) support keyboard navigation and Escape close.
- `guide-autocomplete`: Slash command bar in `chat-prompt-input.component.ts` uses `role="group"` with native `<button>` items; upstream `LkCommand` primitive is wired for future palette use.
