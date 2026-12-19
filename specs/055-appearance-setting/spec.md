# Feature Specification: Appearance setting (spec 055)

**Feature Branch**: `055-appearance-setting` (worktree `/Users/jeanclaudevd/AI-Suite/job_agent-055`, from `main`)
**Created**: 2026-12-19
**Status**: Draft, for the PO's review
**Input**: PO request: More > Appearance with System (default), Light, Dark; saved per device; applied before first paint; tokens only; accessible radio group with 44 px targets. Out of scope: a server-side per-user setting.

## Problem

The `web/` front follows the device's `prefers-color-scheme` and nothing else. Someone who wants the app dark while the phone is light (or the reverse) has no way to say so. `web/src/styles/tokens.css` already carries both palettes and a `data-theme` override, but nothing sets it.

## User scenarios and testing

### US1 (P1): Choose how the app looks
From **More**, the owner opens **Appearance** and picks **System**, **Light** or **Dark**. The app changes at once, without a reload.
- *Independent test*: pick Dark on a light-system device: the whole app is dark and the choice shows as selected.
- Acceptance: (1) System is selected the first time. (2) Choosing Light or Dark applies it immediately everywhere in `web/`. (3) Choosing System follows the device again, including when the device switches while the app is open.

### US2 (P1): No flash
Opening or reloading the app shows the chosen look from the first painted frame: no white flash before a dark choice, no dark flash before a light one.
- *Independent test*: with Dark saved and a light system, a reload never paints a light frame (the attribute is on `<html>` before the stylesheet is applied; asserted by a test on the head script order, and checked by eye on staging).

### US3 (P2): Remembered on this device
The choice is kept on the device (browser storage) and survives reloads and restarts. Another device keeps its own choice.
- Acceptance: storage that is blocked or full (private mode, policy) never breaks the app: it falls back to System for that session and the picker still works for the session.

## Requirements

- **FR-001** More lists an **Appearance** entry that opens `/more/appearance` (reachable from the More screen on phone and desktop).
- **FR-002** The page offers exactly three options, **System** (default), **Light**, **Dark**, as one radio group with a visible legend, one short line of help under each option, and the current choice pre-selected.
- **FR-003** The choice is stored on the device under one key (`job_agent.appearance`) as `system`, `light` or `dark`, inside `try/catch` (read, write, and the access to the storage object itself). An unknown or missing value reads as `system`.
- **FR-004** Light sets `data-theme="light"` on `<html>`, Dark sets `data-theme="dark"`, System removes the attribute so the existing `prefers-color-scheme` rules apply. No new colour values are introduced; every colour comes from `tokens.css` variables.
- **FR-005** A small blocking script in `<head>` (same origin, before the module script and before the stylesheet) applies the stored choice before first paint. It reads the same key and the same three values as the app (a test pins the two together).
- **FR-006** With System selected, a change of the device's scheme is followed live (no reload).
- **FR-007** The browser chrome colour (`theme-color`) matches the chosen look, including the explicit Light on a dark device and the reverse.
- **FR-008** Accessibility: native radio inputs in a `fieldset` with a `legend`; each option's whole row is the label and at least 44 px high (`--hit`); focus is visible; the selected state is not conveyed by colour alone; the page is operable by keyboard (arrows move between options).
- **FR-009** Nothing is sent to the server. No API, schema or storage change.

## Success criteria

- **SC-001** The three choices apply with no reload and no frame of the wrong look on reload (head script before the module script; pure-function tests; checked on staging on an iPhone and a desktop).
- **SC-002** With storage disabled the app opens and works in System; no console error.
- **SC-003** Contrast and target-size checks of the new page pass in both looks (44 px rows; text on surface at the existing token contrast).
- **SC-004** Zero raw colour values in the new CSS (a test scans it).

## Assumptions

- The two palettes in `tokens.css` are complete and already reviewed; this spec does not change them.
- "Per device" means the browser's `localStorage` on that device and origin. A different browser on the same device is a different "device" for this purpose.
- The Streamlit tracker is unaffected (it has its own theme).

## Non-goals

- A server-side, per-user appearance setting or syncing across devices (a later spec if wanted).
- New colours, a third theme, scheduled (day/night) switching, text-size or motion settings.
- Any change to the API, the database, `core/` or the tracker.

## Constraints

- Constitution: `web/` is React + Vite + TypeScript with no third-party runtime resources (the head script is our own file); progressive and operational after every step (XI); the web front keeps no business logic (IV): this is presentation only.
- CLAUDE.md: a spec touching `web/` needs a mockup approved by the PO before implementation (T001), and the evals gate runs before `/speckit-implement` for UI specs.

## Open points (recommendation each)

1. **Where the entry sits on More.** Recommend a row "Appearance" under Master CV, showing the current choice as its value ("System"). Alternative: a top-of-screen segmented control (rejected: three taps vs one on a settings page the PO asked for).
2. **Explicit Light on a dark device and `color-scheme`.** Recommend setting `color-scheme` through the same attribute (already in `tokens.css`) so native controls and scrollbars follow. No extra work.
