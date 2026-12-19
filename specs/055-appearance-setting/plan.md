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
   - `applyAppearance(mode, root)`: `light|dark` set `data-theme`, `system` removes it; also updates the two `theme-color` metas (explicit modes set both to that mode's colour, System restores the media-specific defaults). `root` and the metas are injected so the function is testable without a DOM.
   - `watchSystem(onChange, matchMedia)`: subscribes to `(prefers-color-scheme: dark)` so System follows the device live; returns an unsubscribe.
2. **`web/public/theme-init.js`**: a ~15-line classic script that reads the same key, validates the same three values, sets `data-theme` and the `theme-color` metas. Loaded as `<script src="/theme-init.js"></script>` in `<head>` **before** the module script and the stylesheet link Vite injects; synchronous so the attribute exists before first paint. A test pins the key, the values and the attribute name against `appearance.ts` and checks the script's position in `index.html`.
3. **`web/src/features/more/AppearancePage.tsx`** at `/more/appearance`: `fieldset` + `legend` "Appearance", three native radios in `label` rows (title + one help line: System "Follow this device", Light "Always light", Dark "Always dark"), `onChange` applies and saves. CSS in `app.css` uses tokens only; rows `min-height: var(--hit)`; `:focus-visible` outline from the existing focus token; the selected row also shows a check icon (not colour alone).
4. **More screen** (`App.tsx` `/more` route): an "Appearance" link row beside Master CV, showing the current value.
5. **Boot**: `main.tsx` calls `applyAppearance(readAppearance(...))` once (idempotent with the head script) and starts `watchSystem`.

## Test strategy (tests first)

- `appearance.test.ts`: parse (valid, junk, null), read with a throwing `getStorage` and a throwing `getItem`, save returning false when `setItem` throws, apply for each mode (attribute set/removed, metas), `watchSystem` follows a simulated media change and unsubscribes.
- `theme-init.test.ts`: the script text contains the same key and the three values; it runs against a stub root and yields the same attribute as `applyAppearance` for each mode and for a throwing storage; `index.html` loads it in `<head>` before `/src/main.tsx` and before any stylesheet.
- `AppearancePage.test.ts` (`renderToString`): a `fieldset` with a `legend`, exactly three radios with labels, System checked by default, the stored choice checked when present.
- CSS guard: the new rules use `var(--hit)` for the row height, contain no hex/rgb colour literal, and define `:focus-visible`.
- Existing `a11y.test.ts` contrast checks stay green (palettes unchanged).

## Release

Branch, CI green on the exact SHA, staging on that SHA (LinkedIn off, from the newest prod backup), the PO checks on an iPhone and a desktop (no flash, each choice, storage-blocked private window), ff-only merge, deploy only on the PO's explicit go, SHA and health checks. Web-only, so no API or schema gate; the evals gate still runs before implement because it is a UI spec.

## Risks

- **A flash on first ever load** is impossible to test headlessly here: mitigated by the synchronous head script and a structural test; confirmed by eye on staging (SC-001).
- **Two copies of the read logic** (script and module): pinned by the parity test.
- **`theme-color` on iOS standalone PWAs** may only update on next launch: documented, not a blocker.
