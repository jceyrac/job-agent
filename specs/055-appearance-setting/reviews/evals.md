# Evals gate — spec 055 Appearance setting

**Reviewer**: evals (Claude, orchestrator chat) · **Date**: 2026-12-19
**Inputs**: `spec.md`, `plan.md`, `tasks.md` (commit e831477), `mockups/` (approved 2026-12-19)

## Verdict: PASS with conditions E1–E4

The spec is small, web-only and additive; the default (System) equals today's behaviour, so the risk of regression is low. Every FR maps to a test in tasks T003–T006 or to a staging check in T012. The conditions below are folded into implementation; none needs a new PO decision.

## Traceability

| Requirement | Covered by |
|---|---|
| FR-001 More row → `/more/appearance` | T005 (row + current value), T009 |
| FR-002 three radios, legend, help lines, default System | T005 |
| FR-003 one key, try/catch around storage access, read and write | T003 |
| FR-004 data-theme set/removed, tokens only | T003, T006 |
| FR-005 blocking head script, parity with app code | T004 (+ E2) |
| FR-006 System follows the device live | T003 `watchSystem` (+ E4), T012 |
| FR-007 theme-color follows the choice | T003 (+ E1), T012 |
| FR-008 accessibility | T005, T006 (+ E3), T012 |
| FR-009 nothing sent to the server | diff review at T011: no change outside `web/` |
| SC-001..SC-004 | T004, T006, T012 |

## Conditions

- **E1 theme-color with an explicit choice.** `web/index.html` has two `theme-color` metas with `media` queries (`#F8FAFC` light, `#0B1120` dark). With Light chosen on a dark device both metas must carry the light value (or the `media` must be dropped while the choice is explicit), and System must restore the original pair exactly. T003 asserts both metas for each of the three modes on both device schemes. Take the colours from the existing metas, not new literals.
- **E2 order is checked on the built page.** The source `index.html` has no stylesheet link: Vite injects it at build time. T004 must assert the order on `web/dist/index.html` after `npm run build` (theme-init script in `<head>`, classic, no `defer`/`async`/`type=module`, before the module script and before every `<link rel="stylesheet">`), not only on the source file. `theme-init.js` must also end up in `dist/` and be served under the same CSP as today.
- **E3 focus ring on the row.** The mockup draws the ring on the whole row while the native radio is visually hidden. Keep the input focusable (no `display:none`/`visibility:hidden`), draw the ring with `:has(input:focus-visible)` or `:focus-within` on the row, and include that rule in the T006 guard. Arrow keys must still move between the three options (native radio behaviour, same `name`).
- **E4 keep `watchSystem` minimal.** With System, the colours already follow the device through the existing `prefers-color-scheme` rules and the media metas, so FR-006 holds without JavaScript. `watchSystem` is only needed if some code reads the current scheme in JS. If nothing does, drop it from T003/T010 and note it in the plan; if it stays, it must unsubscribe and be tested as planned.

## Notes (no action required)

- When storage is blocked, the page must keep the chosen value in React state for the session and not re-read storage on every render (it would snap back to System).
- iOS standalone (Home Screen) may only pick up a new `theme-color` on next launch: accepted in the plan's risks; checked by eye at T012.
- T001 (mockup) is done: approved boards are in `mockups/`. T002 (this gate) is done. Implementation may start at T003.
