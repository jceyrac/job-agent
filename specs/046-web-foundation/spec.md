# Feature Specification: Web front foundation — signed-in app shell and read-only Feed on the phone (roadmap step 8, release R0)

**Feature Branch**: `046-web-foundation`

**Created**: 2026-12-03

**Status**: Draft (mockups approved 2026-12-03; spec not yet clarified)

**Input**: PRD `docs/prd-web-front.md` release R0 — "Stack decision + constitution amendment, auth on mobile, design tokens, app shell, deploy as a compose service." PO decisions 2026-12-03: **D1 = React + Vite + TypeScript**, **D2 = Tailscale identity**, typeface Inter, no command palette.

## Context (verified against source on branch `036b-cv-agent-revision-fidelity`, 2026-12-03)

### What exists
- **API** (`api/main.py`): FastAPI v1, `root_path="/api"`, listens on `127.0.0.1:8601` on verva; served over the tailnet at `https://verva.taild1340b.ts.net:8443/api` by `tailscale serve`. Routers: catalogue, me, tasks, ingest (34 routes).
- **Auth** (`api/deps.py`): `Authorization: Bearer <token>` only. Tokens are stored hashed, carry `user_id` + `scopes`, resolved by `JobStorage.resolve_api_token`. Failed attempts are logged, not blocked. There is **no browser session** and no notion of a human login.
- **Services** (`docker-compose.yml`): `tracker` (Streamlit :8501), `api` (:8601), `worker`, `agent`. Internal clients reach the API at `http://api:8601` on the compose network.
- **Exposure plan** (`docs/api-exposure.md`): `web/` is to be served **from the same 8443 origin at `/`**, next to `/api`, so the browser needs no CORS. It also states: the moment the front introduces HTTP-only session cookies, CSRF protection becomes mandatory.
- **Design**: approved mockups and the "Quiet Cockpit" design system — `specs/046-web-foundation/mockups/README.md`, `design-system/DESIGN.md`, `design-system/tokens.css`.

### Rules that apply
- Constitution v2.1.1, *Architecture Constraints › Dépendances*: "La stack de `web/` est fixée par sa première spec." **This spec is that first spec.** No principle changes meaning, so a PATCH/MINOR amendment recording the stack is enough (see FR-012).
- `CLAUDE.md` › Dependencies still says "Streamlit UI stays Streamlit-native"; it must be reworded so it governs `tracker/` only, not `web/`.
- Principle VII: tailnet-only, least-privilege scopes. Principle XI: app operational at every step, flag/rollback, no schema deploy at month end.

## Clarifications

### Session 2026-12-04

- Q: What should R0 let the user do? → A: Foundation plus a **read-only Feed** (infinite-scroll list, open a job); no status changes yet (those stay in Streamlit until R1).
- Q: Which Feed filters in R0? → A: Score chips only (All / Hot / Solid / Maybe); the full filter sheet and text search move to R1.
- Q: How long does a sign-in session last? → A: ~~12 hours, renewed silently~~ superseded the same day by the next answer.
- Q: Should the app install on the phone's home screen? → A: Yes: home-screen icon and full-screen launch; no offline mode.
- Q (cto plan review): Do we need server-side sessions in R0? → A: No. The Tailscale identity is checked on every request on the trusted path; no cookie, no session store, no schema change. Sessions come later with the public-exposure login (`docs/api-exposure.md`).
- Q (cto plan review): How is the trusted path isolated from the other containers? → A: The `api` service runs on the host network; the trusted listener binds verva's loopback (`tailscale serve`'s only target), the listener for the other containers binds the Docker bridge gateway. Proven by a topology test on staging.


## User Scenarios & Testing *(mandatory)*

### User Story 1 — Open the app on my phone, already signed in (Priority: P1)

Jean Claude opens the web app's address on his iPhone (Tailscale connected). He lands in the app, signed in as himself, without typing a password or pasting a token. His name shows in the app. If Tailscale is off, he sees a clear message instead of a blank page.

**Why this priority**: Without a login that works on the phone, nothing in R1–R6 is usable. It is also the security foundation every later page relies on.

**Independent Test**: From the phone on the tailnet, open the address → the shell loads and shows the signed-in user from `/v1/me`. From a browser off the tailnet → the address is unreachable. From a tailnet device whose Tailscale login is not on the allowed list → "not authorised" page, no data.

**Acceptance Scenarios**:

1. **Given** the phone is on the tailnet and its Tailscale login is on the allowed list, **When** Jean Claude opens the app, **Then** the shell shows his name, with no login form.
2. **Given** he closes the tab or the home-screen app, **When** he opens it again later, **Then** he is signed in straight away, with nothing to type.
3. **Given** a tailnet device whose login is not on the allowed list, **When** it opens the app, **Then** it sees "This device isn't allowed" and every `/v1` call returns 401.
4. **Given** a device is removed from the tailnet, **When** it tries to open the app, **Then** it is refused immediately (it can no longer reach the address).
5. **Given** an existing agent or the Streamlit tracker using a bearer token, **When** they call the API after this change, **Then** they behave exactly as before.

---

### User Story 2 — Navigate the app shell (Priority: P1)

He moves between the four sections — Feed, Applications, Network, More — with a bottom bar on the phone and a left rail on a desktop browser. Applications, Network and More show a short "coming in a next release" state with a link to the matching Streamlit page (Feed is built — User Story 3), so the shell is honest about what is not built yet.

**Why this priority**: The shell, navigation and design tokens are what every following page (R1 Feed first) plugs into.

**Independent Test**: Load the app at 390 px and 1440 px wide; switch tabs; every tab shows its placeholder and a working link to the Streamlit equivalent; keyboard-only navigation reaches every tab.

**Acceptance Scenarios**:

1. **Given** a phone-width screen, **When** the app loads, **Then** the bottom bar shows Feed, Applications, Network, More, with Feed active.
2. **Given** a screen ≥ 1024 px, **When** the app loads, **Then** the same four items appear as a left rail.
3. **Given** the Applications, Network or More tab, **When** it is opened, **Then** it shows a placeholder naming what arrives and a link to the Streamlit page that does it today.
4. **Given** the OS is in dark mode, **When** the app loads, **Then** it uses the dark theme of the design system.

---

### User Story 3 — Browse my feed on the phone, read-only (Priority: P1)

He opens the Feed tab and scrolls through his scored jobs: one compact row per job (score, title, company · location · work mode, age), best scores first, more loading as he scrolls. Hot / Solid / Maybe chips narrow the list. Tapping a row opens the job: title, company, score and reason, attributes, the sites it was seen on, and the description. To archive or prepare, he still uses Streamlit (a link on the job page opens it there).

**Why this priority**: Gives R0 real daily value from the phone at almost no extra risk: read-only, and `/v1/me/feed` already pages with `limit`/`offset`.

**Independent Test**: On the phone, open Feed → first page shows; scroll to the end of the page → the next page loads; tap a row → the job opens; "Open in Streamlit" goes to the same job in the tracker.

**Acceptance Scenarios**:

1. **Given** jobs he has not acted on yet, **When** he opens Feed, **Then** they are listed score first, then newest, in compact rows as in the approved mockup.
2. **Given** the end of the loaded rows, **When** he scrolls further, **Then** the next page loads without a full reload, and a "Loading more jobs…" row shows while it does.
3. **Given** the Hot chip, **When** he taps it, **Then** only jobs scored 9–10 remain, and the list restarts from the top.
4. **Given** a row, **When** he taps it, **Then** the job page opens with score and reason, attributes, sources and description, and a link to the same job in Streamlit; there is no Archive or Prepare button in R0.
5. **Given** no jobs match, **When** the list is empty, **Then** an empty state explains why and offers to clear the chip.

---

### User Story 4 — Ship it without risk to the daily tool (Priority: P1)

The new front is deployed through the usual flow (branch → exact-SHA staging → ff-only merge → deploy → SHA check). Streamlit, the API's existing clients, the nightly cron and the worker are untouched. If something goes wrong, the web front can be switched off without a redeploy.

**Why this priority**: Constitution XI — the tracker is in daily use.

**Independent Test**: Deploy to staging (:10000) then prod; run the definition-of-done checks; switch the front off with the flag and confirm the API and Streamlit still work.

**Acceptance Scenarios**:

1. **Given** the deploy, **When** the next nightly run executes, **Then** it completes as before.
2. **Given** the deploy, **When** the tracker smoke test runs (feed, status change, job page), **Then** it passes.
3. **Given** the front is switched off by its flag, **When** the address is opened, **Then** it no longer serves the app, and `/api` and Streamlit are unaffected.

---

### User Story 5 — A foundation that later pages build on quickly (Priority: P2)

When R1 starts, the developer (Claude Code) finds: the design tokens wired in, the components named as in the design system, a typed API client generated from `api/openapi.json`, and lint/type-check/tests running in CI.

**Why this priority**: Saves rework in every following release, but has no direct user value on its own.

**Independent Test**: Change one token value → the shell's look changes everywhere. Regenerate the API client after an OpenAPI change → type errors surface in CI.

**Acceptance Scenarios**:

1. **Given** `api/openapi.json` changes, **When** the client is regenerated, **Then** a mismatch in the front fails the type check in CI.
2. **Given** a pull request touching `web/`, **When** CI runs, **Then** lint, type check and front-end tests must pass, alongside the existing `ruff`/`pytest` gates.

### Edge Cases

- Tailscale on the phone is off or disconnected → the address does not resolve; nothing to handle in the app, but the PWA/bookmark must not cache a stale signed-in state that shows data offline.
- A request reaches the API **with Tailscale identity headers but not through `tailscale serve`** (e.g. from another container on the compose network) → it must not be trusted as a signed-in user.
- A device is removed from the tailnet → it can't reach the app at all, immediately.
- A state-changing request comes from another origin (a page on another site open in the same browser) → rejected (Origin check).
- The allowed-users list is empty or misconfigured → the app refuses everyone and logs why; the API's bearer-token clients keep working.
- Month end → R0 has no schema change, so it is not blocked by the month-end rule.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The web front MUST be served on the same tailnet origin as the API (`https://<verva>.<tailnet>.ts.net:8443/`), with the API remaining at `/api`, so the browser needs no CORS.
- **FR-002**: The system MUST sign the user in from the Tailscale identity of the requesting device and MUST NOT ask for a password or a pasted token.
- **FR-003**: Tailscale identity MUST be trusted only on requests that arrived through `tailscale serve`; the same headers on any other path MUST be ignored. The trusted listener MUST NOT be reachable from any other container (verified on staging: a request from the `worker` container to it fails to connect).
- **FR-004**: A Tailscale login MUST map to a `user_id` only through an explicit allowed list in configuration; unknown logins get no access.
- **FR-005**: The user MUST be identified on every request from the Tailscale identity on the trusted path; R0 has no session store and sets no auth cookie. No API secret is ever exposed to the page's script or stored in `localStorage`.
- **FR-006**: State-changing requests identified by Tailscale identity MUST be protected against cross-site requests (Origin check), because Serve adds the identity to any request the browser sends, including ones triggered by another site.
- **FR-007**: A request identified by Tailscale identity MUST carry only the scopes the front needs (user-space read and write, `tasks:run`); `tasks:pipeline` and `ingest` MUST NOT be granted to it.
- **FR-008**: Existing bearer-token authentication MUST keep working unchanged for the tracker, worker, agents and scripts.
- **FR-009**: The front MUST render the app shell from the approved mockups: bottom bar on narrow screens, left rail ≥ 1024 px, four sections, light and dark themes from the design-system tokens, Inter self-hosted.
- **FR-010**: Applications, Network and More MUST show a placeholder with a link to the Streamlit page that covers it today, until their release replaces them.
- **FR-019**: The front MUST be installable on the iPhone home screen with its own icon and name, opening full screen without browser bars; it MUST NOT cache user data for offline use.
- **FR-016**: Feed MUST list the user's jobs not yet acted on from `/v1/me/feed`, score first then newest, in compact rows (approved mockup), loading further pages with `limit`/`offset` as the user scrolls.
- **FR-017**: Feed MUST offer Hot (9–10) / Solid (7–8) / Maybe (5–6) / All chips as filters; unscored jobs appear under All (Principle IX).
- **FR-018**: Opening a job MUST show title, company, location, posting age, score and reason, attributes, source links and description, read-only, with a link to the same job in Streamlit. R0 MUST NOT change any status.
- **FR-011**: The front MUST load no third-party resources at runtime (fonts, icons, scripts, analytics); everything is bundled at build time (Principle VII).
- **FR-012**: The constitution MUST record the `web/` stack (React + Vite + TypeScript, Node build only — no Node server at runtime) and `CLAUDE.md` MUST scope the "Streamlit-native" rule to `tracker/` only.
- **FR-013**: The front MUST be deployable through the existing release flow (staging on its own port, exact SHA, CI-gated) and switchable off by a flag without redeploying the API.
- **FR-014**: CI MUST run lint, type check and tests for `web/` on every change touching it, and a typed API client MUST be generated from `api/openapi.json`.
- **FR-015**: The shell MUST meet WCAG 2.2 AA (contrast from the tokens, visible focus, 44 px targets, keyboard navigation).

### Key Entities

- **Allowed Tailscale login**: a Tailscale user login mapped to a `user_id`. Configuration, not user data.

### Non-goals

- Status changes, Archive, Prepare, filters beyond the score chips, search — R1. Applications, Network, More pages — later releases.
- Public exposure, own domain, sign-up, passwords, passkeys, multi-user onboarding (`docs/api-exposure.md` stays the plan for that).
- Removing or changing Streamlit, or bearer tokens.
- Offline mode and push notifications.
- Master CV in the database, cursor paging, CV editing — separate specs.
- A Node.js server in production.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From the phone on the tailnet, the signed-in shell is usable within 2 seconds of opening the address, with zero credentials typed.
- **SC-002**: 100 % of requests carrying forged Tailscale identity headers from inside the compose network are rejected (regression test that fails before the fix).
- **SC-003**: A device not on the allowed list sees no user data in any response.
- **SC-004**: Definition of done (Principle XI): next nightly cron OK, tracker smoke test OK, parity script green, FELFEL and Lausanne cases unchanged.
- **SC-005**: The front can be switched off and on again in under 1 minute without redeploying the API.
- **SC-007**: On the phone, the first page of the Feed shows within 2 seconds of opening the tab, and each next page within 1 second of reaching the end of the list.
- **SC-006**: Lighthouse accessibility score ≥ 95 on the shell at 390 px and 1440 px.

## Assumptions

- **Verified 2026-12-04 (Tailscale docs):** `tailscale serve` adds `Tailscale-User-Login` and `Tailscale-User-Name` to proxied requests and strips those headers if a client sends them itself; it does not set them for traffic from tagged devices, and Tailscale advises that the backend listen on localhost only. Consequence: before R0 the `api` container listened on `0.0.0.0:8601` inside the compose network, reachable by the other containers; R0 therefore moves `api` to host networking with the trusted listener on verva's loopback (Clarifications 2026-12-04, FR-003). Jean Claude's phone and Mac must be user (untagged) devices.
- The built front is static files served next to the API (by the API process or a small static server); no new always-on runtime beyond that.
- Only Jean Claude is on the allowed list; the `user_id` seam stays as in Principle III.
- Staging uses the existing staging port (`:10000`) per `docs/api-exposure.md`.

## Review links

- Mockups (approved 2026-12-03): `mockups/README.md`
- UX review: `reviews/ux-lead.md` · scope review: `reviews/pm-twin.md`
- Design system: `design-system/DESIGN.md`, `design-system/tokens.css`
