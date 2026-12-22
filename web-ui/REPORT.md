# Accessibility Report (`web-ui`)

- **Compliance Status**: CONDITIONAL (static gate passing; manual screen-reader/zoom checkpoints pending)
- **Compliance Profile**: Standard (WCAG 2.2 AA / EN 301 549)
- **Verification Independence**: self-reported
- **Standard version**: 1.0.0
- **Static gate (verify-a11y.py)**: PASS (0 error(s), 1 warning(s)) — run on: 2026-12-21

## 1. Scope
Phase 4 Angular 22 client (`web-ui/src/`): `ShellComponent`, `DashboardComponent`, `ExplorerComponent`, `TaskTraceComponent`, and `angular.lk` UI primitives under `web-ui/src/app/components/ui/`.

## 2. Contrast Verification
Verified in repository root [DESIGN.md](../DESIGN.md) and [A11Y-DECISIONS.md](A11Y-DECISIONS.md):
- `#0a0a0a` on `#e05d38` (`--primary`): `5.46:1` PASS
- `#4f5563` on `#e8ebed` (light `--muted-foreground` / `--background`): `6.24:1` PASS
- `#333333` on `#ffffff` / `#e8ebed` / `#dddfe2`: `12.63:1` / `10.55:1` / `9.46:1` PASS
- `#e5e5e5` on `#1c2433` / `#2a3040` / `#2a303f` (dark): `12.35:1` / `10.45:1` / `10.46:1` PASS

## 3. Referenced Component Guides (`A11Y.md §7`)
- `guide-navigation` — Skip link, collapsible `<nav aria-label="Primary">`, breadcrumb landmark, `aria-current="page"`.
- `guide-buttons` — Native `<button>` controls, focus rings, accessible names on icon-only toggles.
- `guide-forms` — Explicit `<label for="...">` associations on search inputs.
- `guide-form-controls` — Native `<select>` and `<input type="checkbox">` controls.
- `guide-tabs-accordion` — WAI-ARIA APG Tabs (`tablist`, `tab`, `tabpanel`, `ArrowLeft`/`ArrowRight`) in Explorer.
- `guide-tables` — Semantic `<table>` with `<caption>` and `<th scope="col">` in Explorer and Task Trace.
- `guide-loading-skeleton` — `aria-busy="true"` container and `aria-hidden="true"` shapes.
- `guide-toasts-notifications` — Standing `role="status"` live region and `role="alert"` disconnected banner.
- `guide-modals` — Mobile sidebar drawer in `sidebar.ts` uses `role="dialog"`, `aria-modal="true"`, Escape close, and backdrop dismiss.
