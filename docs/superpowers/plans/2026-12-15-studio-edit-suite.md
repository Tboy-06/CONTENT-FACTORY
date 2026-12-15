# Studio edit-suite look Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle every studio page as a neutral-grey edit suite with one teal accent and Bahnschrift headings, one primary button per page, and no sign-off bar over the Review preview.

**Architecture:** Nearly every colour comes from `frontend/src/styles/tokens.css`, so the palette and type change there and reach all pages. A Python test reads the token file and checks contrast and neutrality, so a later edit cannot quietly break them. Page edits are limited to which buttons are primary and the Review layout.

**Tech Stack:** React 19, Tailwind v4 (`@theme` in `index.css`), plain CSS tokens; pytest for the token test.

**Spec:** `docs/superpowers/specs/2026-12-15-studio-edit-suite-design.md`

## Global Constraints
- Dark: `--bg #161617`, `--page #1a1a1b`, `--gl #212122`, `--gl2 #29292a`, `--tx #e8e8e6`, `--mu #a3a3a0`, `--faint #969693`, `--ac #0f7f80`, `--ac-text #4cc3c3`.
- Light: `--bg #ececea`, `--page #f4f4f2`, `--gl #ffffff`, `--gl2 #f7f7f6`, `--tx #1a1a1a`, `--mu #5a5a57`, `--faint #6b6b68`, `--ac #0d7173`, `--ac-text #0b6b6e`.
- Display type: `Bahnschrift` at `font-stretch: 87.5%`, weight 500, `tabular-nums`; body stays Segoe UI Variable.
- No new dependencies, no gradients, glows or second accent; stack stays React + Tailwind.
- After every design task: error check (console on each changed page, `npx tsc --noEmit -p .`, `npm run build`, backend tests, screenshots light and dark).

## Review Focus
- Light mode: pages that hard-code dark colours (`.light-adapt-surface` overrides) must stay readable.
- Video thumbnails and the monitor must stay on the always-dark slab in light mode.
- Disabled accent buttons (opacity) must still read as buttons.
- Timecodes that change every frame must not jitter (tabular digits checked in the browser).
- Keyboard focus ring must be visible on the new teal and on the grey panels.

---

### Task 1: Tokens and type

**Files:** Modify `frontend/src/styles/tokens.css`, `frontend/src/index.css`. Test: `tests/test_studio_tokens.py`.

- [ ] Write `test_text_and_accent_contrast` (tx, mu, faint and ac-text on `--gl` and `--page` >= 4.5:1; white on `--ac` >= 4.5:1, both modes), `test_surfaces_are_neutral` (max-min of RGB <= 3 for bg/page/gl/gl2), `test_display_font_is_bahnschrift` (`--font-display` starts with "Bahnschrift").
- [ ] Run, expect FAIL (blue-tinted cobalt palette, no `--font-display`).
- [ ] Set the Global Constraints values; add `--font-display`; `.page-title`, `h1-h3`, `.figure`, `.timecode` use it with `font-stretch: 87.5%` and tabular digits.
- [ ] Run, expect PASS. Error check. Commit.

### Task 2: One primary per page; Review overlap

**Files:** Modify `frontend/src/App.tsx` (header New video becomes secondary), `frontend/src/pages/Create.tsx` (per-hook Render becomes secondary), `frontend/src/pages/QC1.tsx`.

- [ ] QC1: one `primaryAction` = unsaved edits ? "Save & re-sync" : sample ? "Approve & render full" : "Approve & prepare pack"; every other approve/regenerate button is secondary.
- [ ] QC1: the sticky sign-off bar must not cover the sticky preview: page bottom padding = bar height, and the preview column's sticky height leaves room for the bar.
- [ ] Error check: tsc, build, console on Overview, Create, Review, Pipeline, Vault, Training, Settings; screenshots light and dark. Commit and push.
