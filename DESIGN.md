# Design System (`buddhi-cli`)

Two-layer token contract shared across the Angular 22 + `angular.lk` WebUI (`web-ui/src/styles.css`) and Textual TUI (`src/buddhi/tui/themes.py`), derived from `buddhi-ai` with WCAG 2.2 AA contrast remediations.

## Layer 1 — Primitive & Semantic Tokens (WCAG 2.2 AA)

| Token | Light (OKLCH / Hex) | Dark (OKLCH / Hex) | Usage & Verified Contrast |
| --- | --- | --- | --- |
| `--background` | `oklch(0.9383 0.0042 236.4993)` / `#e8ebed` | `oklch(0.2598 0.0306 262.6666)` / `#1c2433` | Base app canvas |
| `--foreground` | `oklch(0.3211 0 0)` / `#333333` | `oklch(0.9219 0 0)` / `#e5e5e5` | Primary body text (`10.55:1` light / `12.35:1` dark) |
| `--card` | `oklch(1.0 0 0)` / `#ffffff` | `oklch(0.3106 0.0301 268.6365)` / `#2a3040` | Elevated panels & cards |
| `--sidebar` | `oklch(0.9030 0.0046 258.3257)` / `#dddfe2` | `oklch(0.3100 0.0283 267.7408)` / `#2a303f` | Navigation sidebar |
| `--primary` / `--ring` | `oklch(0.6397 0.1720 36.4421)` / `#e05d38` | `oklch(0.6397 0.1720 36.4421)` / `#e05d38` | Borders, icons, focus rings (`>=3.0:1` UI) |
| `--primary-foreground` | `oklch(0.14 0 0)` / `#0a0a0a` | `oklch(0.14 0 0)` / `#0a0a0a` | AA remediated button text on `#e05d38` (`5.5:1+`) |
| `--primary-text` | `oklch(0.47 0.16 36.44)` / `#b13918` | `oklch(0.74 0.14 36.44)` / `#f28d6a` | AA remediated inline accent text (`>=4.5:1`) |
| `--destructive` | `oklch(0.55 0.21 25.33)` / `#c92a2a` | `oklch(0.55 0.21 25.33)` / `#c92a2a` | AA remediated destructive button with white text (`>=4.5:1`) |
| `--destructive-foreground` | `oklch(1.0 0 0)` / `#ffffff` | `oklch(1.0 0 0)` / `#ffffff` | Text on destructive buttons |
| `--muted-foreground` | `oklch(0.46 0.023 264.36)` / `#525866` | `oklch(0.7155 0 0)` / `#a3a3a3` | AA remediated muted text (`>=4.5:1` light & dark) |
| `--accent` / `--accent-foreground` | `#d6e4f0` / `#1e3a8a` (`8.65:1`) | `#2a3656` / `#bfdbfe` (`10.95:1`) | Active/selected highlights |
| `--border` | `oklch(0.9022 0.0052 247.8822)` / `#d8dde3` | `oklch(0.3843 0.0301 269.7337)` / `#3f4860` | Dividers & hairlines |

## Layer 2 — Typography & Components

- **Fonts** (bundled locally via `@fontsource/*`, zero external CDNs):
  - Sans: `Geist`
  - Mono: `Geist Mono`
  - Serif: `Source Serif 4`
- **WebUI Shell**: `angular.lk` primitives (`LkSidebarProvider`, `LkSidebar`, `LkSidebarInset`, `LkButton`, `LkDialog`, `LkAlertDialog`, `LkDropdownMenu`, `LkToaster`, `LkTabs`, `LkCard`, `LkBadge`).
- **TUI Parity**: Textual themes `buddhi-dark` and `buddhi-light` consume the exact sRGB hex tokens above.
- **Motion**: Honor `@media (prefers-reduced-motion: reduce)` in WebUI and `NO_COLOR`/reduced-motion in TUI.
