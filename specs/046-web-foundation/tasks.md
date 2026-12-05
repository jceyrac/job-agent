# Tasks: Web front foundation — signed-in shell + read-only Feed (R0)

**Input**: `specs/046-web-foundation/` (spec.md, plan.md, research.md, data-model.md, quickstart.md)

**Model assignment (PO)**: DeepSeek → React shell, Feed, CI. Claude model → session/identity code
(identity middleware, allowed-list map, FR-003 boundary, Origin check). Marked per task below.

**Deploy split (S1)**: the host-networking / identity change is shipped as **release A first**
(T004–T012), with one good nightly cron observed, before the front ships as **release B** — because
`web_front_enabled` rolls back the front, not the topology change.

**Format**: `[ID] [P?] [Story] Description`

---

## Phase 1: Setup

- [X] T001 [P] Scaffold `web/` with Vite + React + TypeScript (`web/package.json`, `web/vite.config.ts`, `web/index.html`); pin `react`, `react-dom`, `react-router`, `vite`, `typescript`, `vitest`, `openapi-typescript`, `lucide-react`, and `eslint` to versions ≥ 14 days old; add self-hosted Inter in `web/src/styles/`.
- [X] T002 Multi-stage `Dockerfile`: a Node stage builds `web/` into static assets; the runtime image copies them and ships **without Node** (build arg `GIT_SHA` preserved).
- [X] T003 [P] CI for `web/` (`.github/workflows/`): `npm ci`, `npm run lint` (eslint), `npm run typecheck`, `npm run test`, `npm run build`, gated on `web/**` changes; build `web/` before the image so a broken front fails CI, not the deploy.

## Phase 2: Foundational — identity + topology (release A, blocking)

- [X] T004 [US1] Write the FR-003 unit regression test in `tests/test_identity.py`: a request to the **internal** listener with a forged `Tailscale-User-Login` is anonymous → 401, no session. **Must fail first** (before the middleware exists).
- [X] T005 [review: Claude chat before staging] Write the identity middleware in `api/identity.py`: trust keyed by the local listener port (`request.scope["server"][1]`) — **trust** `Tailscale-User-Login`/`Tailscale-User-Name` on the edge listener, **strip** both on the internal listener before auth (FR-003).
- [X] T006 Put `api` on `network_mode: host` in `docker-compose.yml`; bind the edge listener to `127.0.0.1:8601` and the internal listener to the bridge gateway `:8600`; keep `/v1` bearer-token auth unchanged (FR-008).
- [X] T007 Move the `tracker`, `worker` and `agent` API base URL to `http://host.docker.internal:8600` (`docker-compose.yml`, `JOB_AGENT_API_URL` env).
- [X] T008 [review: Claude chat before staging] Allowed-list config → `user_id` map (`api/identity.py`), resolved at startup; per-request identity resolution on the edge listener (FR-002, FR-004, FR-005). **Grant the identity path exactly `read:me`, `write:me`, `tasks:run`** — never `tasks:pipeline`/`ingest` — and add a test that a `tasks:pipeline` or `ingest` route returns **403** for a Tailscale-identified request (FR-007). Add the **C2 guard test**: the built `web/` bundle contains no token/secret string, and the app writes nothing to `localStorage` except UI preferences.
- [X] T009 [review: Claude chat before staging] Origin/Referer check on state-changing requests identified by Tailscale identity (FR-006).
- [X] T010 Update `scripts/staging.sh` for host networking: its own edge/internal ports (e.g. `127.0.0.1:8602` / gateway `:8610`) and its own `tailscale serve` `/` mapping on `10000`, so staging never binds the prod ports (B4).
- [X] T011 Staging topology test (from inside the `worker` container): `curl -H 'Tailscale-User-Login: x' http://host.docker.internal:8601/v1/me` must **fail to connect** (edge bound to host loopback only), and the same request to `http://host.docker.internal:8600/v1/me` must return **401** (header stripped).
- [X] T012 **Deploy release A** through the release flow (staging → ff-merge → deploy → SHA check); then confirm **one nightly cron run completes** before any front work deploys.

## Phase 3: Front routing + flag

- [ ] T013 Static routing on one edge port: second `tailscale serve` mapping for `/`; `api/static.py` serves the built front at `/` with SPA fallback (`index.html`) for non-`/v1`, non-`/docs`, non-`/openapi.json` paths (FR-001).
- [ ] T014 Add the `web_front_enabled` config key read at request time; off → `/` serves nothing, `/api` unaffected (FR-013).

## Phase 4: US1 — open the app, already signed in (P1)

**Goal**: the shell shows the signed-in user from `/v1/me` with no login form, from the device's Tailscale identity.

- [ ] T015 [US1] The front reads `/v1/me` to show the signed-in name; render the "This device isn't allowed" state when identity is refused (`web/src/app/`).

## Phase 5: US2 — navigate the app shell (P1)

- [ ] T016 [P] [US2] Wire the design tokens (`specs/046-web-foundation/design-system/tokens.css`) into `web/src/styles/`; self-host Inter.
- [ ] T017 [US2] Build the shell: bottom bar / left rail, Feed + Applications + Network + More, placeholders linking to the matching Streamlit page (`web/src/app/`, `web/src/components/`), dark theme via `prefers-color-scheme`.

## Phase 6: US3 — browse my feed, read-only (P1)

- [ ] T018 [P] [US3] Generate the typed API client from `api/openapi.json` (`openapi-typescript` → `web/src/lib/api/`).
- [ ] T019 [US3] Feed list from `/v1/me/feed` (score first then newest), compact rows, Hot/Solid/Maybe/All chips, infinite scroll with `limit`/`offset` and a "Loading more jobs…" row (`web/src/features/feed/`).
- [ ] T020 [US3] Job view: title, company, location, age, score + reason, attributes, sources, description, read-only, "Open in Streamlit" link; empty state.

## Phase 7: US4 — ship it without risk (release B) (P1)

- [ ] T021 [US4] Constitution PATCH recording the `web/` stack (React + Vite + TypeScript, Node build only) in `.specify/memory/constitution.md`.
- [ ] T022 [US4] Edit `CLAUDE.md` to scope "Streamlit-native" to `tracker/` only (FR-012).
- [ ] T023 [US4] PWA: `web/public/manifest.webmanifest` + home-screen icon + full-screen launch, no offline data caching (FR-019).
- [ ] T024 [US4] Document the new `tailscale serve` `/` mapping (prod 8443, staging 10000) and the two listeners in `docs/infrastructure.md` and `docs/api-exposure.md` (S3).
- [ ] T025 [US4] **Deploy release B (front)** and run the definition of done: next **nightly cron OK**, **tracker smoke test** (feed, status change, job page), **parity script green**, **FELFEL and Lausanne cases unchanged**, and `web_front_enabled` off/on < 1 min without redeploying the API (SC-004, SC-005).

## Phase 8: US5 — a foundation later pages build on (P2)

- [ ] T026 [US5] Ensure components are named per `design-system/DESIGN.md` and the typed client regeneration fails CI on an OpenAPI mismatch (FR-014).
- [ ] T027 [US5] Accessibility pass: WCAG 2.2 AA — contrast, visible focus, 44 px targets, keyboard nav; Lighthouse ≥ 95 at 390 px + 1440 px (FR-015, SC-006).

## Phase 9: Polish & validation

- [ ] T028 Run `ruff check .` + `pytest tests/` + `web` lint/typecheck/test; then the SC-001…SC-007 validation in `quickstart.md`.

---

## Dependencies & Execution Order

- **Phase 2 (release A) is blocking** for everything after: T004–T012 first (identity middleware + host networking + topology test), deployed and proven by one nightly cron (T012).
- **Phase 3 (T013–T014)** and the front stories depend on release A being live.
- **US1/US2/US3** are independent of each other, all depend on Phase 3.
- **US4 (release B, T021–T025)** and **US5 (T026–T027)** then **Polish (T028)**.

## Definition of done

SC-001…SC-007: phone sign-in < 2 s with zero credentials; SC-002 (forged header rejected on the
internal listener, edge unreachable from containers); allowed-list isolation; FR-007 scope isolation;
Principle XI checks (nightly cron, tracker smoke, parity, FELFEL/Lausanne); `web_front_enabled`
off/on < 1 min; Lighthouse accessibility ≥ 95.
