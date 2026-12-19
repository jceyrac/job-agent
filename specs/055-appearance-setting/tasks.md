# Tasks: Appearance setting (spec 055)

**Input**: `spec.md`, `plan.md`. Branch `055-appearance-setting`, worktree `/Users/jeanclaudevd/AI-Suite/job_agent-055` (never the 048 checkout).

**Rules**: tests first; a task that is red by design is ticked but committed with the task that makes it green; commit at every green point (web: `cd web && npm run lint && npm run typecheck && npx vitest run && npm run build`; Python is untouched, but `ruff check .` and `python -m pytest tests/` stay green); `git branch --show-current` before each commit; stage explicit paths; trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Tokens only, no new colours. Nothing here touches the API, the database or `core/`.

## Phase 1: Gates (nothing below starts before both are done)

- [X] T001 Mockup of More with the Appearance row and the Appearance page (phone, light and dark, selected and focus states), as `specs/055-appearance-setting/mockups/` HTML. **STOP** for the PO's approval (CLAUDE.md: web specs need an approved mockup).
- [X] T002 Evals gate on spec, plan, tasks and mockup (UI spec). **STOP** if it returns findings; fold them in.

## Phase 2: Tests first (red by design)

- [X] T003 [P] `web/src/lib/appearance.test.ts`: `parseAppearance` (three valid values, junk, null, wrong case); `readAppearance` with a `getStorage` that throws and with a `getItem` that throws; `saveAppearance` returns false when `setItem` throws; `applyAppearance` sets `data-theme` for light and dark, removes it for system, and updates the two `theme-color` metas (restores the defaults for system); both `theme-color` metas for each of the three modes on both device schemes (E1: Light on a dark device gives both light, Dark both dark, System restores the original pair, colours taken from the existing metas). No `watchSystem` (E4: nothing reads the scheme in JS; System follows the device through the existing media rules).
- [X] T004 [P] `web/src/lib/themeInit.test.ts`: `web/public/theme-init.js` uses the same key and the same three values as `appearance.ts`; run against a stub root it yields the same attribute as `applyAppearance` for every mode and for a throwing storage; the order is asserted on the **built** page (E2): the test runs `vite build` into a temp dir and checks `dist/index.html` has the script in `<head>`, classic (no `defer`/`async`/`type=module`), before the module script and every `<link rel="stylesheet">`, and that `theme-init.js` is in the output.
- [X] T005 [P] `web/src/features/more/AppearancePage.test.ts` (`renderToString`): `fieldset` with `legend`, exactly three radios each with a `label`, System checked by default, the stored choice checked when present; the More row shows the current value.
- [X] T006 [P] CSS guard in `web/src/lib/guard.test.ts`: the appearance rules use `var(--hit)` for row height, draw the focus ring on the row with `:has(input:focus-visible)` (E3), never hide the input with `display:none`/`visibility:hidden`, contain no hex/rgb/hsl literal (SC-004).

## Phase 3: Implementation

- [X] T007 `web/src/lib/appearance.ts` (plan, design 1) to make T003 green.
- [X] T008 `web/public/theme-init.js` and the `<script>` tag in `web/index.html` to make T004 green.
- [X] T009 `web/src/features/more/AppearancePage.tsx`, its CSS in `web/src/styles/app.css` (tokens only, rows at `--hit`, visible focus, check icon on the selected row), the `/more/appearance` route and the Appearance row on More in `web/src/App.tsx` to make T005 and T006 green.
- [X] T010 `web/src/main.tsx`: apply once at boot (no `watchSystem`, E4). The page keeps the choice in React state so blocked storage does not snap back to System.
- [ ] T011 Full local check: lint, typecheck, vitest, build, `ruff`, `pytest`; push the branch; CI green on the exact SHA.

## Phase 4: Verify and release

- [ ] T012 Staging on the exact SHA (from the newest prod backup, LinkedIn off first). Checks for the PO on an iPhone and a desktop: each of the three choices; reload with Dark saved on a light device shows no light frame; System follows the device live; a private window with storage blocked still opens and works in System. **STOP** for the PO's go.
- [ ] T013 Merge approval then ff-only merge onto `main` of the exact green SHA; **STOP** with the deploy plan. Deploy only on the PO's explicit go (`scripts/deploy.sh`, SHA and health checks).
