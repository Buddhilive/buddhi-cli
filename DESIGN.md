---
colors:
  light:
    background: "#e8ebed"
    foreground: "#333333"
    card: "#ffffff"
    card-foreground: "#333333"
    popover: "#ffffff"
    popover-foreground: "#333333"
    primary: "#e05d38"
    primary-foreground: "#0a0a0a"
    secondary: "#f3f4f6"
    secondary-foreground: "#4b5563"
    muted: "#f9fafb"
    muted-foreground: "#4f5563"
    accent: "#d6e4f0"
    accent-foreground: "#1e3a8a"
    destructive: "#c5081f"
    destructive-foreground: "#ffffff"
    border: "#d9dde2"
    input: "#f4f5f7"
    ring: "#e05d38"
    sidebar: "#dddfe2"
    sidebar-foreground: "#333333"
    sidebar-primary: "#e05d38"
    sidebar-primary-foreground: "#0a0a0a"
    sidebar-accent: "#d6e4f0"
    sidebar-accent-foreground: "#1e3a8a"
    sidebar-border: "#e5e7eb"
    sidebar-ring: "#e05d38"
  dark:
    background: "#1c2433"
    foreground: "#e5e5e5"
    card: "#2a3040"
    card-foreground: "#e5e5e5"
    popover: "#262b38"
    popover-foreground: "#e5e5e5"
    primary: "#e05d38"
    primary-foreground: "#0a0a0a"
    secondary: "#2a303e"
    secondary-foreground: "#e5e5e5"
    muted: "#2a303e"
    muted-foreground: "#a3a3a3"
    accent: "#2a3656"
    accent-foreground: "#bfdbfe"
    destructive: "#d9382e"
    destructive-foreground: "#0a0a0a"
    border: "#3d4354"
    input: "#3d4354"
    ring: "#e05d38"
    sidebar: "#2a303f"
    sidebar-foreground: "#e5e5e5"
    sidebar-primary: "#e05d38"
    sidebar-primary-foreground: "#0a0a0a"
    sidebar-accent: "#2a3656"
    sidebar-accent-foreground: "#bfdbfe"
    sidebar-border: "#3d4354"
    sidebar-ring: "#e05d38"
typography:
  sans: "'Geist', ui-sans-serif, system-ui, sans-serif"
  mono: "'Geist Mono', ui-monospace, SFMono-Regular, monospace"
  serif: "'Source Serif 4', ui-serif, Georgia, serif"
  measure: "65ch"
spacing:
  unit: "0.25rem"
  header-height: "4rem"
  header-height-collapsed: "3rem"
rounded:
  radius: "0.75rem"
  sm: "calc(var(--radius) - 4px)"
  md: "calc(var(--radius) - 2px)"
  lg: "var(--radius)"
  xl: "calc(var(--radius) + 4px)"
elevation:
  strategy: "crisp-border"
  shadow-sm: "0px 1px 3px 0px hsl(0 0% 0% / 0.10), 0px 1px 2px -1px hsl(0 0% 0% / 0.10)"
---

# Design System (`buddhi-cli` Web UI)

## Overview

A crisp, local-first developer workbench aligned visually with `buddhi-ai` while bound strictly to the `buddhi-cli` loopback daemon (`127.0.0.1:7420`). It pairs a warm terracotta-orange brand accent (`oklch(0.6397 0.1720 36.4421)`) with cool slate surfaces in both light and dark modes, `Geist Mono` as the primary workbench typeface, and `angular.lk` Vega primitives.

Core principles:
- **Truthful local state**: Every view exposes explicit Loading, Connected, Daemon-Disconnected (+ Retry), Empty, and Escalated/Error states.
- **Zero external runtime origins**: Fonts are self-hosted via `@fontsource/*` to satisfy Tauri v2's `default-src 'self'` CSP.
- **Accessible by default**: Standard WCAG 2.2 AA (`>= 4.5:1` normal text, `>= 3.0:1` UI/focus contrast).

## Colors

Tokens live in `web-ui/src/styles.css` as `oklch` CSS custom properties with `@custom-variant dark (&:is(.dark *));`.

### Key Contrast Decisions (Verified WCAG 2.2 AA)

| Pair | Mode | Foreground | Background | Ratio | Result |
| --- | --- | --- | --- | --- | --- |
| Primary button text | Both | `#0a0a0a` (`oklch(0.145 0 0)`) | `#e05d38` (`oklch(0.6397 0.1720 36.4421)`) | **5.46:1** | PASS (white `#ffffff` would be 3.63:1 FAIL) |
| Body text on background | Light | `#333333` | `#e8ebed` | **10.55:1** | PASS |
| Body text on card | Light | `#333333` | `#ffffff` | **12.63:1** | PASS |
| Body text on sidebar | Light | `#333333` | `#dddfe2` | **9.46:1** | PASS |
| Muted text on background | Light | `#4f5563` (`oklch(0.45 0.0234 264.3637)`) | `#e8ebed` | **6.24:1** | PASS (lightened from `0.551` which was 4.04:1 FAIL) |
| Accent text on accent | Light | `#1e3a8a` | `#d6e4f0` | **8.00:1** | PASS |
| Body text on background | Dark | `#e5e5e5` | `#1c2433` | **12.35:1** | PASS |
| Body text on card | Dark | `#e5e5e5` | `#2a3040` | **10.45:1** | PASS |
| Body text on sidebar | Dark | `#e5e5e5` | `#2a303f` | **10.46:1** | PASS |
| Muted text on background | Dark | `#a3a3a3` | `#1c2433` | **6.17:1** | PASS |
| Muted text on card | Dark | `#a3a3a3` | `#2a3040` | **5.22:1** | PASS |
| Accent text on accent | Dark | `#bfdbfe` | `#2a3656` | **8.39:1** | PASS |

Semantic status indicators (`Pending`, `Running`, `Passed`, `Escalated`, 70% context warning, 95% flush) always encode state with **color + icon + text**, never color alone.

## Typography

- **Primary workbench body (`--font-mono`)**: `'Geist Mono'` (400, 500, 600, 700).
- **UI headings / labels (`--font-sans`)**: `'Geist'` (400, 500, 600, 700).
- **Long-form notes / editorial (`--font-serif`)**: `'Source Serif 4'` (400, 600, 700).
- Prose blocks stay within `65ch` for readability. Code diffs and verification logs use `tabular-nums` and scroll horizontally inside bounded containers.

## Layout

Matches the `buddhi-ai` shell geometry:
- Skip link (`#main-content`) first in tab order.
- Collapsible sidebar (`lk-sidebar-provider` / `lk-sidebar`, `<nav aria-label="Primary">`) with brand header, primary navigation (`/`, `/explorer`, `/tasks`), and mobile sheet drawer below desktop breakpoint.
- Main inset (`lk-sidebar-inset`) containing a `4rem` header (sidebar trigger, vertical separator, breadcrumb, connection badge, theme mode toggle), standing `role="status"` live region, optional `role="alert"` daemon-disconnected banner with Retry CTA, and `<main id="main-content" tabindex="-1">`.

## Elevation & Depth

Prefer crisp `1px` `--border` hairlines and tonal surface shifts (`--sidebar` < `--background` < `--card`) over heavy drop shadows. Reserve `--shadow-sm` for popovers and floating dialogs.

## Shapes

Use a unified base radius (`--radius: 0.75rem`) scaled down cleanly: `--radius-xl` (`+4px`) for shells/cards, `--radius-lg` (`--radius`) for panels, `--radius-md` (`-2px`) for buttons/inputs, `--radius-sm` (`-4px`) for chips/badges.

## Components

- **Buttons & Triggers**: Minimum `24x24px` target (prefer `36–44px` height), unbroken `2px` `:focus-visible` outline (`--ring`) with `2px` offset. Primary buttons pair `--primary` fill with `--primary-foreground` (`#0a0a0a`).
- **Cards**: `--card` surface, `1px solid var(--border)`, `rounded-lg`.
- **Tables**: Semantic `<table>` with `<caption>` and `<th scope="col">`; row selection via `<button>`, never clickable `<tr>`.
- **Tabs (Explorer)**: WAI-ARIA APG `tablist` / `tab` / `tabpanel` with `ArrowLeft` / `ArrowRight` roving tabindex.
- **Inputs**: Always paired with visible `<label for="...">` elements.
- **Progress / 8K Context Gauge**: Native `<progress>` or `role="progressbar"` with `aria-valuenow`, `aria-valuemin="0"`, `aria-valuemax="8000"`, plus explicit threshold text (`Normal`, `Warning >= 5600`, `Flush >= 7600`).

## Do's and Don'ts

- **Do** use Angular `{{ interpolation }}` / `[textContent]` for all daemon-sourced strings (`last_diff`, `last_error_summary`, `log_line`, `memory_notes`, `graph_nodes`).
- **Do** self-host fonts via `@fontsource/*` and keep zero external network calls.
- **Do** pair every icon-only button with an explicit `aria-label`.
- **Don't** place white text on `#e05d38` (`--primary`) for normal-sized text (`3.63:1` fails WCAG 2.2 AA).
- **Don't** use `[innerHTML]`, `DomSanitizer.bypassSecurityTrust*`, or clickable `<div>`/`<tr>` elements.
- **Don't** port in-browser WebLLM, IndexedDB, RAG worker, PWA update, or sponsor widgets into `buddhi-cli/web-ui/`.
