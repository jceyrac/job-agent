# Tasks: Web front foundation — signed-in shell + read-only Feed (R0)

**Input**: `specs/046-web-foundation/` (spec.md, plan.md, research.md, data-model.md, quickstart.md)

**Model assignment (PO)**: DeepSeek → React shell, Feed, CI. Claude model → session/identity code
(identity middleware, allowed-list map, FR-003 boundary, Origin check). Marked per task below.

**Format**: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [ ] T001 [P] Scaffold `web/` with Vite + React + TypeScript (`web/package.json`, `web/vite.config.ts`, `web/index.html`); pin `react`, `react-dom`, `react-router`, `vite`, `typescript`, `vitest`, `openapi-typescript`, `lucide-react` to versions ≥ 14 days old; add self-hosted Inter in `web/src/styles/`.
- [ ] T002 Multi-stage `Dockerfile`: a Node stage builds `web/` into static assets; the runtime image copies them and ships **without Node** (build arg `GIT_SHA` preserved).
- [ ] T003 [P] CI for `web/` (`.github/workflows/tests.yml` or a new workflow): `npm ci`, `npm run lint`, `npm run typecheck`, `npm run test`, `npm run build`, gated on `web/**` changes; build `web/` before the image so a broken front fails CI, not the deploy.

## Phase 2: Foundational — identity + topology + routing (blocking)

- [ ] T004 [Claude] Write the identity middleware in `api/identity.py`: trust keyed by the local listener port (`request.scope["server"][1]`) — **trust** `Tailscale-User-Login`/`Tailscale-User-Name` on the edge listener, **strip** both on the internal listener before auth (FR-003).
- [ ] T005 Put `api` on `network_mode: host` in `docker-compose.yml`; bind the edge listener to `127.0.0.1:8601` and the internal listener to the bridge gateway `:8600`; keep `/v1` auth (bearer tokens) unchanged (FR-008).
- [ ] T006 Move the `tracker`, `worker` and `agent` API base URL to `http://host.docker.internal:8600` (`docker-compose.yml`, `JOB_AGENT_API_URL` env) — internal listeners strip identity headers.
- [ ] T007 [Claude] Allowed-list config → `user_id` map (`api/identity.py`), resolved at startup; unknown login → 401/no data (FR-004); per-request identity resolution on the edge listener (FR-002, FR-005).
- [ ] T008 [Claude] Origin/Referer check on state-changing requests identified by Tailscale identity (FR-006).
- [ ] T009 Static routing on one edge port: second `tailscale serve` mapping for `/`; `api/static.py` serves the built front at `/` with SPA fallback (`index.html`) for non-`/v1`, non-`/docs`, non-`/openapi.json` paths (FR-001).
- [ ] T010 Add the `web_front_enabled` config key read at request time; off → `/` serves nothing, `/api` unaffected (FR-013).

## Phase 3: US1 — open the app, already signed in (P1)

**Goal**: the shell shows the signed-in user from `/v1/me` with no login form, from the device's Tailscale identity.

**Independent test**: phone on the tailnet → signed-in shell; off-tailnet → unreachable; non-allowed device → "not authorised".

- [ ] T011 [US1] Regression test in `tests/test_identity.py`: the FR-003 unit test (forged header on the internal listener → 401) **fails before the fix**; the Origin-check test rejects a cross-origin state change.
- [ ] T012 [US1] Staging topology test (documented in `quickstart.md`): from the `worker` container, `curl -H 'Tailscale-User-Login: x' http://127.0.0.1:8601/v1/me` must **fail to connect**, and `… http://host.docker.internal:8600/v1/me` must return **401**.
- [ ] T013 [US1] The front reads `/v1/me` to show the signed-in name; render the "This device isn't allowed" state when identity is refused (`web/src/app/`).

## Phase 4: US2 — navigate the app shell (P1)

**Goal**: four sections, bottom bar (mobile) / left rail (≥1024 px), placeholders with Streamlit links, light/dark themes.

**Independent test**: 390 px + 1440 px, switch tabs, keyboard reaches every tab.

- [ ] T014 [P] [US2] Wire the design tokens (`specs/046-web-foundation/design-system/tokens.css`) into `web/src/styles/`; self-host Inter.
- [ ] T015 [US2] Build the shell: bottom bar / left rail, Feed + Applications + Network + More, placeholders linking to the matching Streamlit page (`web/src/app/`, `web/src/components/`), dark theme via `prefers-color-scheme`.

## Phase 5: US3 — browse my feed, read-only (P1)

**Goal**: scored jobs, score chips, infinite scroll, job view.

**Independent test**: feed first page shows, scroll loads next, chips filter, row opens job + "Open in Streamlit".

- [ ] T016 [P] [US3] Generate the typed API client from `api/openapi.json` (`openapi-typescript` → `web/src/lib/api/`).
- [ ] T017 [US3] Feed list from `/v1/me/feed` (score first then newest), compact rows, Hot/Solid/Maybe/All chips, infinite scroll with `limit`/`offset` and a "Loading more jobs…" row (`web/src/features/feed/`).
- [ ] T018 [US3] Job view: title, company, location, age, score + reason, attributes, sources, description, read-only, "Open in Streamlit" link; empty state.

## Phase 6: US4 — ship it without risk (P1)

**Goal**: deploy through the existing flow, front switchable off by flag, Streamlit/API/cron untouched.

**Independent test**: staging `:10000` → prod; cron OK; tracker smoke test OK; flag off → front stops, `/api` + Streamlit unaffected.

- [ ] T019 [US4] Constitution PATCH recording the `web/` stack (React + Vite + TypeScript, Node build only) in `.specify/memory/constitution.md`.
- [ ] T020 [US4] Edit `CLAUDE.md` to scope "Streamlit-native" to `tracker/` only (FR-012).
- [ ] T021 [US4] PWA: `web/public/manifest.webmanifest` + home-screen icon + full-screen launch, no offline data caching (FR-019).
- [ ] T022 [US4] Deploy check: staging `:10000` then prod; verify `web_front_enabled` off/on < 1 min without redeploying the API.

## Phase 7: US5 — a foundation later pages build on (P2)

**Goal**: tokens wired, components named per the design system, typed client, CI gates.

**Independent test**: change one token → shell look changes everywhere; regenerate the client → type errors surface in CI.

- [ ] T023 [US5] Ensure components are named per `design-system/DESIGN.md` and the typed client regeneration fails CI on an OpenAPI mismatch (FR-014).
- [ ] T024 [US5] Accessibility pass: WCAG 2.2 AA — contrast, visible focus, 44 px targets, keyboard nav; Lighthouse ≥ 95 at 390 px + 1440 px (FR-015, SC-006).

## Phase 8: Polish & validation

- [ ] T025 Run `ruff check .` + `pytest tests/` + `web` lint/typecheck/test; then the SC-001…SC-007 validation in `quickstart.md`.

---

## Dependencies & Execution Order

- **Phase 2 (Foundational) is blocking** for US1 (identity) and US4 (ship): T004–T010 first.
- **US1 (T011–T013)** depends on the identity middleware + topology (T004–T008).
- **US2 (T014–T015)** and **US3 (T016–T018)** are independent of each other and of US1; both depend on the shell/design tokens (T001, T014).
- **US4 (T019–T022)** depends on the flag (T010) and the deploy path.
- **US5 (T023–T024)** and **Polish (T025)** last.

## Definition of done

SC-001…SC-007: phone sign-in < 2 s with zero credentials; SC-002 (forged header rejected on the
internal listener, edge unreachable from containers); allowed-list isolation; Principle XI checks;
`web_front_enabled` off/on < 1 min; Lighthouse accessibility ≥ 95.
