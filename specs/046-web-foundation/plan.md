# Implementation Plan: Web front foundation — signed-in shell + read-only Feed (R0)

**Branch**: `046-web-foundation` | **Date**: 2026-12-04 | **Spec**: `specs/046-web-foundation/spec.md`

## Summary

R0 delivers the foundation of the `web/` front on the phone: a React + Vite + TypeScript
static app served on the **same tailnet origin as the API** (`https://<verva>.<tailnet>.ts.net:8443/`,
API at `/api`), signed in **from the device's Tailscale identity** (no password, no token),
with the four-section app shell, design tokens, and a **read-only Feed** (score chips,
infinite scroll, job view). Streamlit, bearer-token clients, the worker and the nightly cron
are untouched (Constitution XI). This spec is also the **first spec** that fixes the `web/`
stack (Constitution › Architecture Constraints › Dépendances) and scopes the "Streamlit-native"
rule in `CLAUDE.md` to `tracker/` only.

The security-critical piece is **FR-003** — resolved first, below.

## FR-003 resolution (identity trust boundary)

**Problem.** `tailscale serve` adds `Tailscale-User-Login` / `Tailscale-User-Name` to the
requests it proxies and strips any copy a client sends itself, so those headers are authentic
*only* on the tailscale-serve path. But the `api` container binds `0.0.0.0:8601`, so the same
port is also reachable directly on the compose network at `http://api:8601` by the worker,
agent and tracker — and those peers could forge the two headers. Trusting the headers on the
shared port would let any container impersonate the signed-in user.

**Decision — trust by listener, not by header.** The API runs **two listeners on two ports**:

1. **Edge listener** — the only port `tailscale serve` proxies to (host-published
   `127.0.0.1:8601`). Here the identity middleware **trusts** `Tailscale-User-Login` /
   `Tailscale-User-Name`, because `tailscale serve` guarantees them.
2. **Internal listener** — `http://api:8600` on the compose network, **not published to the
   host**. Here the middleware **strips** both headers before authentication, so a forged
   header from any other container is ignored (the request is anonymous).

The trust decision is keyed by the **local listener port** (`request.scope["server"][1]`), so
"is this identity header trustworthy" is a property of *which socket the request arrived on* —
determined by the deployment topology, never by a header a client can set. The worker/agent/
tracker move their API base URL to `http://api:8600`. The edge listener is bound so compose
peers cannot reach it (container-loopback bind + host-loopback publish); the exact binding is
finalized in tasks. `tailscale serve` keeps proxying `https://verva…:8443/api` to the edge port.

**Regression test (SC-002) — fails before the fix.** A request to the **internal** listener
carrying a forged `Tailscale-User-Login` header must be treated as anonymous: no session is
minted and `GET /v1/me` returns 401. Before the fix the single shared port trusts the forged
header and mints a session — the test asserts the failure first, then the fix.

## Technical Context

- **Front**: React + Vite + TypeScript (D1), Node build only — **no Node server at runtime**.
  Inter self-hosted; no third-party runtime resources (FR-011).
- **API**: FastAPI (unchanged) gains the **session + identity** layer and a static-file mount
  for the built front (FR-001, FR-013). The API serves both `/` (static) and `/api` (routes).
- **Auth**: Tailscale identity (D2) → server-side session, HTTP-only/Secure/SameSite cookie,
  12 h lifetime, silent renewal (FR-002, FR-005). Allowed-login → `user_id` map in config (FR-004).
- **Session store**: one new expand-only `sessions` table in the existing SQLite DB via
  `JobStorage` (the browser holds only an opaque cookie). Month-end rule applies (Principle XI).
- **Storage**: existing SQLite (`data/jobs.db`) + a new `sessions` table.
- **Testing**: `pytest` (API session/identity/CSRF, incl. the FR-003 regression test) + Vitest
  for `web/`, typed API client from `api/openapi.json`, lint + type-check in CI (FR-014).
- **Target platform**: iPhone (Safari, Tailscale) + desktop browser; Docker compose on verva.
- **Deploy**: existing flow (branch → exact-SHA staging → ff-only merge → deploy → SHA check),
  front switchable off by a flag without redeploying the API (FR-013).
- **Constraints**: tailnet-only (Principle VII); no schema deploy in the last 5 days of the month.

## Model assignment (PO directive)

- **DeepSeek** (the session's model): the React **shell**, the **Feed**, and the **CI** config.
- **Claude model**: the **session and identity code** (the API middleware, cookie/session store,
  allowed-login mapping, and the FR-003 boundary) — the security-critical path.

## Constitution Check

- **VII (security, least privilege)** — PASS. Tailnet-only; sessions carry only user-space
  read/write + `tasks:run`, never `tasks:pipeline`/`ingest` (FR-007); no secret in the bundle or
  `localStorage` (FR-005); FR-003 makes identity headers unforgeable from the compose network.
- **IV (deterministic structure)** — PASS. No LLM in R0; the front reads `/v1` and renders; the
  signed-in user and allowed-list are deterministic.
- **X (user space)** — PASS. The front is keyed by `user_id` via `/v1/me`; the allowed-login map
  is configuration, not user data; `sessions` is user-scoped.
- **XI (migration, always operational)** — PASS. Streamlit and bearer-token clients untouched
  (FR-008); the front is behind a flag (FR-013); the `sessions` table is expand-only and
  gated by the month-end rule.
- **V (surgical)** — PASS. New `web/` tree + a thin `api/` session/identity layer; no change to
  `core/storage.py` beyond the `sessions` table (the spec explicitly owns this).
- I, II, III, VI, VIII, IX — not applicable to R0 (no scraping/scoring/profile changes).

## Project Structure

```text
web/                          # NEW — React + Vite + TypeScript (Node build only)
├── src/
│   ├── app/                  # router, shell (bottom bar / left rail), providers
│   ├── features/feed/        # Feed list, score chips, infinite scroll, job view (read-only)
│   ├── components/           # design-system components (tokens)
│   ├── lib/api/              # typed client generated from api/openapi.json
│   └── styles/               # tokens (Inter, light/dark)
├── public/                   # PWA manifest, home-screen icon, self-hosted font
├── index.html
├── vite.config.ts
└── package.json

api/
├── session.py                # server-side session store (opaque cookie) — Claude
├── identity.py               # Tailscale identity middleware + FR-003 trust boundary — Claude
├── static.py                 # static front mount at `/`
└── routers/session.py        # sign-in/refresh/CSRF endpoints — Claude

tests/
├── test_session_identity.py  # FR-003 regression test + session/CSRF tests
└── web/ (vitest)             # front tests (in web/ or tests/web/)
```

**Structure Decision**: a new `web/` tree (static SPA) + a thin session/identity layer in `api/`;
the API serves the built front, so no new always-on runtime beyond the existing `api` service.

## Complexity Tracking

None — no constitution violation to justify.
