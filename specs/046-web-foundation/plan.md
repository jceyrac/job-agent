# Implementation Plan: Web front foundation — signed-in shell + read-only Feed (R0)

**Branch**: `046-web-foundation` | **Date**: 2026-12-04 | **Spec**: `specs/046-web-foundation/spec.md`

## Summary

R0 delivers the foundation of the `web/` front on the phone: a React + Vite + TypeScript
static app served on the **same tailnet origin as the API** (`https://<verva>.<tailnet>.ts.net:8443/`,
API at `/api`), signed in **from the device's Tailscale identity on every request** (no password,
no token, no session store), with the four-section app shell, design tokens, and a **read-only
Feed** (score chips, infinite scroll, job view). Streamlit, bearer-token clients, the worker and
the nightly cron are untouched (Constitution XI). This spec is the **first** that fixes the `web/`
stack (Constitution › Architecture Constraints › Dépendances) and scopes the "Streamlit-native"
rule in `CLAUDE.md` to `tracker/` only.

The security-critical piece is **FR-003** — resolved first, below.

## FR-003 resolution (identity trust boundary)

**Problem.** `tailscale serve` adds `Tailscale-User-Login` / `Tailscale-User-Name` to the requests
it proxies and strips any copy a client sends itself, so those headers are authentic *only* on the
tailscale-serve path. The other compose containers reach the API on the compose network, where
they could forge the two headers. Trusting the headers on a shared port would let any container
impersonate the signed-in user.

**Decision — isolate the edge listener with host networking, trust by listener.** The `api` service
runs with **`network_mode: host`** and binds two sockets:

1. **Edge listener** — `127.0.0.1:8601`, verva's true loopback (Tailscale's recommendation), the
   only port `tailscale serve` proxies to. Here the identity middleware **trusts**
   `Tailscale-User-Login` / `Tailscale-User-Name`.
2. **Internal listener** — the Docker bridge gateway `:8600` (e.g. `172.17.0.1:8600`), reached by
   the `tracker`, `worker` and `agent` via `host.docker.internal:host-gateway`. Here the middleware
   **strips** both headers before authentication, so a forged header from any container is ignored.

Because `network_mode: host` puts the `api` on the host network namespace, the edge listener's
`127.0.0.1` is the **host** loopback — unreachable from any other container (their `127.0.0.1` is
their own). Only root on verva (or `tailscale serve`) can reach the edge listener, which is the same
trust as today. The trust decision is keyed by the **local listener port** (`scope["server"][1]`).

**Topology test on staging (SC-002) — fails before the fix.** From inside the `worker` container:
`curl -H 'Tailscale-User-Login: x' http://host.docker.internal:8601/v1/me` must **fail to connect**
(the edge is bound to the host loopback only), and the same forged request to
`http://host.docker.internal:8600/v1/me` must return **401** (identity stripped). The unit test on
`scope["server"]` proves the middleware logic; the topology test proves the network.

## Technical Context

- **Front**: React + Vite + TypeScript (D1), Node build only — **no Node server at runtime**. Inter
  self-hosted; no third-party runtime resources (FR-011). SPA deep links (`/jobs/:id`) fall back to
  `index.html` for non-API paths only.
- **API**: FastAPI (unchanged) gains the **identity** layer, a static-file mount for the built front,
  and the `web_front_enabled` flag; `api` moves to host networking (above).
- **Auth**: per-request Tailscale identity on the trusted path (D2); **no session store, no auth
  cookie** in R0 (FR-005). Allowed-login → `user_id` map in configuration (FR-004). An `Origin` check
  guards state-changing requests (FR-006), because `tailscale serve` adds the identity to any request
  the browser sends, including cross-site ones.
- **Storage**: **none new** — no `sessions` table, no change to `core/storage.py` (which is frozen).
- **Testing**: `pytest` (identity/Origin, incl. the FR-003 unit + staging topology tests) + Vitest for
  `web/`, a typed API client from `api/openapi.json`, lint + type-check in CI (FR-014).
- **Target platform**: iPhone (Safari, Tailscale) + desktop browser; Docker compose on verva.
- **Deploy**: existing flow (branch → exact-SHA staging → ff-only merge → deploy → SHA check); the
  front is switchable off via the `web_front_enabled` config key (FR-013) without redeploying the API.

## Model assignment (PO directive)

- **DeepSeek** (the session's model): the React **shell**, the **Feed**, and the **CI** config.
- **Claude model**: the **session and identity code** — the identity middleware, allowed-login map,
  and the FR-003 boundary (the security-critical path). (No session *store*, but the trust boundary
  and identity mapping are still Claude's.)

## Constitution Check

- **VII (security, least privilege)** — PASS. Tailnet-only; identity requests carry only
  `read:me`/`write:me`/`tasks:run`, never `tasks:pipeline`/`ingest` (FR-007); no secret in the bundle
  or `localStorage` (FR-005); FR-003 makes identity unforgeable from any container.
- **IV (deterministic structure)** — PASS. No LLM in R0; the front reads `/v1` and renders; identity
  and allowed-list are deterministic.
- **X (user space)** — PASS. The front is keyed by `user_id` via `/v1/me`; the allowed-login map is
  configuration, not user data.
- **XI (migration, always operational)** — PASS. Streamlit and bearer-token clients untouched
  (FR-008); the front is behind the `web_front_enabled` flag (FR-013); **no schema change**, so the
  month-end rule is moot.
- **V (surgical)** — PASS. New `web/` tree + a thin `api/` identity layer; `core/storage.py` is not
  touched (frozen).
- I, II, III, VI, VIII, IX — not applicable to R0.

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
├── identity.py               # Tailscale identity middleware + FR-003 trust boundary — Claude
├── static.py                 # static front mount at `/` + SPA fallback + web_front_enabled flag
└── routers/                  # (unchanged) /v1 routers

Dockerfile                    # multi-stage: Node build stage → runtime image without Node
docker-compose.yml            # api → network_mode: host; tracker/worker/agent → host.docker.internal:8600

tests/
├── test_identity.py          # FR-003 unit + topology test, Origin/CSRF test
└── web/ (vitest)             # front tests
```

**Structure Decision**: a new `web/` tree (static SPA) + a thin identity/static layer in `api/`; the
API serves the built front, so no new always-on runtime beyond the existing `api` service (now on
host networking).

## Key tasks to make explicit (cto should-fix 3–7)

1. Static + API routing on one edge port (second `tailscale serve` mapping for `/`, SPA fallback for
   non-`/v1`, `/docs`, `/openapi.json` paths) + tests.
2. `web_front_enabled` config key read at request time (rolls the front off in seconds, FR-013).
3. New dependencies pinned with versions ≥ 14 days old (react, react-dom, react-router, vite,
   typescript, vitest, openapi-typescript, lucide-react, self-hosted Inter).
4. Multi-stage Docker build (Node build stage, Node absent at runtime); CI builds `web/` before the
   image so a broken front fails CI, not the deploy.
5. Constitution PATCH recording the `web/` stack; `CLAUDE.md` edit scoping "Streamlit-native" to
   `tracker/`; moving the three internal clients to `:8600` (FR-012).

## Complexity Tracking

The host-networking / identity change is a **topology change that `web_front_enabled` cannot roll
back** — undoing it requires redeploying the previous SHA (Constitution XI). It is therefore shipped
as **release A first** (identity middleware + host networking + moving clients to `:8600` + the
topology test), with one good nightly cron observed, before the front (release B) deploys. Staging
also needs its own host-network ports (`127.0.0.1:8602` / gateway `:8610`) so it never binds the prod
ports. No other violation to justify.
