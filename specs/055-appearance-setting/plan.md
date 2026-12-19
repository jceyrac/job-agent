# Implementation Plan: Appearance setting (spec 055)

**Branch**: `055-appearance-setting` | **Spec**: `spec.md` | **Scope**: `web/` only

## Summary

`tokens.css` already defines the light palette, the dark palette under `@media (prefers-color-scheme: dark) :root:not([data-theme="light"])`, and an explicit `:root[data-theme="dark"]`. This spec only **sets or removes the `data-theme` attribute** from a stored device choice, before first paint, and adds the picker. No new colours, no API.

## Technical context

React 18 + Vite + TypeScript, react-router, vitest (node environment; DOM-free tests use `renderToString` and small stubs). Browser storage: `localStorage`. No new dependency.

## Constitution check

| Principle | Result |
|---|---|
| I, VIII, X (catalogue / purity / user space) | Not touched: no data, no server. |
| IV (no business logic in the front) | Presentation preference only. |
| VII (no provider names) | Not touched. |
| "No third-party runtime resources" | The head script is a same-origin file in `web/public/`. |
| XI (progressive; operational after every step) | Additive; default System equals today's behaviour. |

## Design

1. **`web/src/lib/appearance.ts` (pure, tested)**
   - `APPEARANCE_KEY = "job_agent.appearance"`, `type Appearance = "system" | "light" | "dark"`, `parseAppearance(raw: unknown): Appearance` (anything else is `system`).
   - `readAppearance(getStorage: () => Storage)`: the access and the read are both inside `try/catch`; failure gives `system`.
   - `saveAppearance(mode, getStorage): boolean`: `try/catch`, returns false on failure (the session keeps the choice in memory).
   - `applyAppearance(mode, root)`: `light|dark` set `data-theme`, `system` removes it; also updates the two `theme-color` metas (E1): the first run records each meta's own value in `data-default` (the colours stay those of `index.html`, no new literals); Light sets both metas to the light meta's default, Dark both to the dark meta's default, System restores each meta's own default exactly. `root` and the metas are injected so the function is testable without a DOM.
   - **No `watchSystem`** (evals E4): with System selected the colours already follow the device through the existing `prefers-color-scheme` rules and the two media `theme-color` metas, so FR-006 holds without JavaScript, and no code reads the scheme in JS. Not built.
2. **`web/public/theme-init.js`**: a ~15-line classic script that reads the same key, validates the same three values, sets `data-theme` and the `theme-color` metas. Loaded as `<script src="/theme-init.js"></script>` in `<head>` **before** the module script and the stylesheet link Vite injects; synchronous so the attribute exists before first paint. A test pins the key, the values, the attribute name and the `data-default` convention against `appearance.ts`. The order is asserted on the **built** page (E2): the test runs `vite build` into a temp directory and checks `dist/index.html` (script in `<head>`, classic, no `defer`/`async`/`type=module`, before the module script and before every stylesheet link) and that `theme-init.js` is in the output. The app has no CSP header today (checked: none in `api/`, compose or the web build), so the same-origin file needs no exception.
3. **`web/src/features/more/AppearancePage.tsx`** at `/more/appearance`: `fieldset` + `legend` "Appearance", three native radios in `label` rows (title + one help line: System "Follow this device", Light "Always light", Dark "Always dark"), `onChange` applies and saves. CSS in `app.css` uses tokens only; rows `min-height: var(--hit)`; the focus ring is drawn on the whole row with `:has(input:focus-visible)` (E3), the native radio stays focusable (visually hidden by clipping, never `display:none`/`visibility:hidden`) so arrow keys move between the three options (same `name`); the selected row also shows a check icon (not colour alone). The page keeps the chosen value in React state, so blocked storage does not snap it back to System on re-render.
4. **More screen** (`App.tsx` `/more` route): an "Appearance" link row beside Master CV, showing the current value.
5. **Boot**: `main.tsx` calls `applyAppearance(readAppearance(...))` once (idempotent with the head script).

## Test strategy (tests first)

- `appearance.test.ts`: parse (valid, junk, null), read with a throwing `getStorage` and a throwing `getItem`, save returning false when `setItem` throws, apply for each mode (attribute set/removed) and both metas for each of the three modes (E1: Light on a dark device gives both light, Dark both dark, System restores the original pair).
- `theme-init.test.ts`: the script text contains the same key and the three values; it runs against a stub root and yields the same attribute and metas as `applyAppearance` for each mode and for a throwing storage; the built `dist/index.html` (E2) loads it in `<head>`, classic, before the module script and before every stylesheet.
- `AppearancePage.test.ts` (`renderToString`): a `fieldset` with a `legend`, exactly three radios with labels, System checked by default, the stored choice checked when present.
- CSS guard: the new rules use `var(--hit)` for the row height, contain no hex/rgb colour literal, draw the focus ring on the row with `:has(input:focus-visible)` (E3), and never hide the input with `display:none`/`visibility:hidden`.
- Existing `a11y.test.ts` contrast checks stay green (palettes unchanged).

## Release

Branch, CI green on the exact SHA, staging on that SHA (LinkedIn off, from the newest prod backup), the PO checks on an iPhone and a desktop (no flash, each choice, storage-blocked private window), ff-only merge, deploy only on the PO's explicit go, SHA and health checks. Web-only, so no API or schema gate; the evals gate still runs before implement because it is a UI spec.

## Risks

- **A flash on first ever load** is impossible to test headlessly here: mitigated by the synchronous head script and a structural test; confirmed by eye on staging (SC-001).
- **Two copies of the read logic** (script and module): pinned by the parity test.
- **`theme-color` on iOS standalone PWAs** may only update on next launch: documented, not a blocker.
