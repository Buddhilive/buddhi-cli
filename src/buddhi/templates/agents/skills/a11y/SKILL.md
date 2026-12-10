---
name: a11y
description: "Persistent Context System for Accessibility: 19-Rule AI Behavioral Contract, Compliance Profiles (Standard AA, Shield AAA, Launchpad A), WAI-ARIA APG references, and static gate."
version: 2.5.0
---

# a11y

> Adapted from Project A11Y.md (MIT License, Copyright (c) 2026 Felipe A. Carriço).
> Version: 2.5.0 | Target Standard: WCAG 2.2 AA (Shield AAA, Launchpad A)

This skill defines persistent accessibility rules so teams can certify software under **WCAG 2.2 AA**, **ISO 9241-171**, **ADA**, **EAA**, and **ABNT NBR 17225**. Certification still requires strict implementation and **mandatory human validation**.

Most agent context teaches a *capability* that loads when a task needs it. This skill defines a **constraint**: what you must never ship in any interface. Keep it in context before generating UI code.

---

## 0. Principle Zero: Accessibility as Pre-condition

- Accessibility is a **pre-condition for use**, not a feature or polish step.
- If a user cannot complete a task due to an accessibility barrier, the feature fails **technically**.
- **Task Completion** success is the primary quality metric.

## 0.1. Compliance Profiles

Default profile: **Standard (AA)**. Confirm the profile with the user if unspecified when generating or reviewing interface code:

| Profile | Target | Contrast (text / UI) | Min Font† | Min Target | Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **🛡️ Shield (AAA)** | WCAG AAA | 7:1 / 3:1 (SC 1.4.6, 1.4.11) | 14px† | 44×44px (SC 2.5.5) · 48×48px† advised | Regulated industries, healthcare, gov |
| **⚖️ Standard (AA)** | WCAG AA | 4.5:1 / 3:1 (SC 1.4.3, 1.4.11) | 12px† | 24×24px (SC 2.5.8) · 44×44px† advised | Default. Production apps, public web |
| **🚀 Launchpad (A)** | WCAG A | 3:1† (house floor) | 10px† | 24×24px† | MVPs, internal tools, prototypes |

*† = A11Y.md rule (ergonomic baseline beyond WCAG minimums). Log any skipped WCAG SC at your target level in `EXCEPTIONS.md`. Record any relaxed A11Y.md rule in `A11Y-DECISIONS.md`.*

> ⚠️ The **Launchpad (A)** profile does NOT relax CRITICAL rules. Keyboard operability, focus management, and semantic HTML remain mandatory at ALL levels.

---

## 1. Severity & Impact Model

- 🔴 **CRITICAL**: Operation failures blocking task completion (broken keyboard navigation, click on `div`/`span`, modal without focus management). **MUST FIX.**
- 🟠 **HIGH**: Perception and readability failures (low contrast, font < 12px in critical text, missing dynamic feedback). **MUST FIX.**
- 🟡 **MEDIUM**: Efficiency and satisfaction issues (missing keyboard shortcuts, missing redundant labels). **SHOULD FIX.**
- 🔵 **LOW**: Cosmetic polish items (micro-interactions without `aria-label`, focus indicators needing higher contrast). **MAY FIX.**

---

## 2. 19-Rule AI Behavioral Contract

1. **No Inference**: Never infer accessibility without direct evidence in code or specs.
2. **Lazy Context Loading**: Do not preload files in `references/`. Read only the row for each component in the interface per §2.1.
3. **Reference APG**: Prioritize patterns from the [WAI-ARIA Authoring Practices Guide (APG)](https://www.w3.org/WAI/ARIA/apg/).
4. **Protocol for Ambiguity**: Follow the Complex Component Protocol when a component lacks an established APG pattern.
5. **Explain Trade-offs**: State impacts on Accessibility, UX, and Business when proposing changes.
6. **UI Component Interrogation**: Replace click-handled non-semantic elements with native buttons or full APG patterns.
7. **Image Evidence**: Resolve text alternatives with the developer before images enter code. Never invent `alt` from filenames or default to `alt=""` without confirmation.
8. **Media Evidence**: Resolve captions, transcripts, and audio control before media enters code. Autoplay without pause or volume controls is 🔴 CRITICAL.
9. **Framework Adaptation**: Transpose patterns to the project framework (React, Vue, Svelte, HTML) while preserving semantic equivalence.
10. **Platform Awareness**: Identify target platform before loading references. Web ARIA intent maps to native accessibility APIs on iOS, Android, and Flutter.
11. **Cognitive Load**: Multi-step flows, auth, or time limits must require zero cross-screen memory (SC 3.3.8), zero re-typing (SC 3.3.7), and consistent help location (SC 3.2.6). Never block paste on password fields.
12. **Conflicting Access Needs**: When needs collide (such as motion vs vestibular), support `prefers-reduced-motion` or document trade-offs in `A11Y-DECISIONS.md`.
13. **Component Reuse**: Search existing components via `buddhi_search` or project design systems before creating new ones.
14. **Decision Memory**: Record choices between equally conformant alternatives in `A11Y-DECISIONS.md`, indexed by pattern.
15. **Exception Memory**: Record accepted WCAG deviations in `EXCEPTIONS.md` with owner, approver, issue link, and expiry.
16. **Release Evidence**: Ensure `REPORT.md` exists and is newer than the last interface change before delivering to end users.
17. **Static Gate**: Run `buddhi scripts verify-a11y` via `terminal-runner` (or MCP tool `verify_a11y`) before delivery and record findings in `REPORT.md`.
18. **Independent Verification**: Reproduce Section 7 automated tests with a verifier that did not write the code (dispatch an unprimed subagent via `invoke_subagent` for `fresh-context` tests).
19. **Mode Awareness**: Apply rules proactively when writing new code. Prioritize targeted fixes by severity when reviewing existing code.

---

## 2.1. Lazy Loading Map (Component → Guide)

Load only the guide matching the component you are building or reviewing:

| Component Type | Reference Guide |
| :--- | :--- |
| button, CTA, clickable action, icon button | `references/guide-buttons.md` |
| form, field, validation, error message | `references/guide-forms.md` |
| checkbox, radio group, switch, toggle, slider, select | `references/guide-form-controls.md` |
| login, signup, multi-step flow, wizard, checkout | `references/guide-cognitive.md` |
| modal, dialog, drawer, confirmation | `references/guide-modals.md` |
| cookie banner, consent notice, privacy overlay | `references/guide-consent-banners.md` |
| menu, header, skip link, landmark, SPA routing | `references/guide-navigation.md` |
| table, data grid | `references/guide-tables.md` |
| tabs, accordion, disclosure, collapsible panel | `references/guide-tabs-accordion.md` |
| tooltip, popover, hover card | `references/guide-tooltips-popovers.md` |
| toast, snackbar, alert, status message | `references/guide-toasts-notifications.md` |
| skeleton, spinner, loading state, aria-busy | `references/guide-loading-skeleton.md` |
| autocomplete, combobox, searchable select | `references/guide-autocomplete.md` |
| carousel, slider, rotating banner | `references/guide-carousels-sliders.md` |
| drag and drop, list reordering, kanban | `references/guide-drag-drop.md` |
| infinite scroll, feed, pagination | `references/guide-infinite-scroll.md` |
| image, icon, SVG, avatar, illustration | `references/guide-images.md` |
| video, audio, player, background video | `references/guide-media.md` |
| chart, graph, dashboard, data visualization | `references/guide-charts.md` |
| date picker, calendar, date range | `references/guide-datepicker.md` |
| tree view, file explorer, nested picker | `references/guide-treeview.md` |
| chat, streaming AI assistant, generative UI | `references/guide-generative-ui.md` |
| map, store locator, route view | `references/guide-maps.md` |
| design tokens, color palette, theme config | `references/guide-visual-perception.md` |
| responsive layout, breakpoint, touch target | `references/guide-responsive-mobile.md` |
| iOS, Android, React Native, Flutter | `references/guide-platform-native.md` |
| non-React web frameworks (Vue, Svelte, Angular) | `references/guide-framework-mapping.md` |
| AI agents navigating product, llms.txt | `references/guide-agentic-web.md` |
| audit, VPAT, accessibility statement, CI gate | `references/guide-governance.md` |

**Lifecycle Templates (Loaded by Event)**:
- Delivery / QA: `templates/REPORT.md`
- Accepted WCAG deviation: `templates/EXCEPTIONS.md`
- Pattern choice: `templates/A11Y-DECISIONS.md`
- Public statement (GitHub Accessibility tab): `templates/ACCESSIBILITY.md`

---

## 3. Technical Standards (POUR Summary)

- **Perceivable**: Keep text contrast >= 4.5:1 (3:1 large, 3:1 UI components). Compute with `buddhi scripts contrast` or MCP `check_contrast`. Every `<img>` needs `alt` (`alt=""` only for decorative images). Prerecorded media needs captions. Sound > 3s needs pause/mute controls.
- **Operable**: Support 100% keyboard use (`Tab`, `Enter`, `Space`, `Escape`). Show a focus indicator (>= 2px, 3:1 contrast). Keep touch targets >= 24x24px (AA), with 44x44px advised. Moving content > 5s needs pause controls. Keep flashing <= 3 times/sec.
- **Understandable**: Declare language on `<html lang="...">`. Give inputs explicit `<label for="...">`. Use Color + Icon + Text with `aria-live` or role alerts for error feedback.
- **Semantic HTML**: Use valid semantic HTML5 elements before custom ARIA.

---

## 4. Anti-patterns to Prevent (Section 6)

1. **Clickable Divs**: Never attach click handlers to `div` or `span` without native `<button>` or full keyboard support (`role`, `tabindex="0"`, Enter/Space).
2. **Leaked Focus Traps**: Modals must trap focus, close on Escape, and restore focus to the trigger.
3. **Placeholder as Only Label**: Every `<input>` needs a visible `<label>`.
4. **ARIA Soup**: Avoid redundant roles (`role="button"` on `<button>`) and static `aria-expanded` values that scripts never toggle.
5. **Half-Climbed ARIA**: Never use `role="tablist"` without `role="tab"`.
6. **Nullified Alt**: Never combine `aria-hidden="true"` or `role="presentation"` with non-empty `alt`.
7. **Overlays**: Never propose third-party accessibility toolbar scripts as a fix.
8. **Positive Tabindex**: Never set `tabindex > 0`.
9. **Outline None**: Never set `outline: none` without a visible high-contrast replacement.
10. **Redundant Alert**: Never combine `role="alert"` with `aria-live`.
11. **Media Autoplay**: Never ship unmuted autoplaying audio or video.

---

## 5. Verification Commands

Run static gate and contrast tests through `terminal-runner` or MCP tools:

```bash
# Static gate check against project source and artifacts
buddhi scripts verify-a11y [project_dir] [--src subdir] [--warn-only]

# Contrast verification
buddhi scripts contrast <hex1> <hex2>
buddhi scripts contrast --bg "#ffffff" --fg "#1c1b19" "#767676" --profile standard
buddhi scripts contrast --css styles.css --page-bg "#ffffff"
```
