# Research — 046 web front foundation (R0)

## FR-003 — Tailscale identity trust boundary

- **Decision (PO, 2026-12-04): host networking.** The `api` service runs `network_mode: host` and
  binds two sockets: the **edge** listener on `127.0.0.1:8601` (host loopback, `tailscale serve`'s
  only target → trust identity) and the **internal** listener on the Docker bridge gateway
  `:8600` (reached by `tracker`/`worker`/`agent` via `host.docker.internal:host-gateway` → strip
  identity). Trust is keyed by the local port (`scope["server"][1]`).
- **Rationale**: the earlier two-listener-on-bridge design could not isolate the edge port (a
  container binding to publish `127.0.0.1:8601` is reachable by compose peers). With host
  networking, `127.0.0.1` is the *host's* loopback, unreachable from containers; only root/`tailscale
  serve` can reach it — the same trust as today. No source-IP sniffing, no shared secret.
- **Alternatives considered**: a dedicated `edge` network (cto finding 1b) — works but depends on
  which interface IP Docker publishes to, and is easier to break in a later compose edit; rejected.

## Identity model (no sessions)

- **Decision (PO, 2026-12-04): per-request identity, no session store.** Every request on the edge
  listener carries an authentic `Tailscale-User-Login` (Serve strips client-sent copies); the API
  maps it to `user_id` on each request via the allowed list. No cookie, no `sessions` table, no
  renewal, **no change to `core/storage.py`** (frozen), no month-end schema concern. Removing a
  device from the tailnet cuts access immediately.
- **Rationale**: smaller than a server-side session, and sessions aren't needed until public
  exposure (login), where they arrive anyway (`docs/api-exposure.md`).
- **Alternatives considered**: a `sessions` table with 12 h sliding renewal — rejected; the naive
  renewal (bump `expires_at` without re-reading the identity/allowed list) would keep an active
  session alive indefinitely.

## CSRF (FR-006) — still required

- **Decision**: an `Origin`/`Referer` check on state-changing requests, because `tailscale serve`
  adds the identity to any request the browser sends — including one triggered by another site.
  No cookie means no `SameSite` defence, so the Origin check is the enforcement.

## Static + API routing on one port (FR-001)

- **Decision**: `tailscale serve` maps `https://<verva>…:8443/` → the edge listener for the static
  front and `/api` → the same listener's API routes. The app serves `/v1/*`, `/docs`, `/openapi.json`
  and the built front at `/`, with SPA deep links (`/jobs/:id`) falling back to `index.html` for
  non-API paths only. Tests cover both.
- **Rationale**: same origin → no CORS; one edge port keeps the FR-003 boundary simple.

## Feature flag (FR-013)

- **Decision**: a `web_front_enabled` config key read at request time (Principle XI). Off → the `/`
  static mount serves nothing and the API keeps working. Rolls back in seconds, testable.
- **Alternatives considered**: removing the `/` Serve mapping — an ops step, not a flag; rejected.

## Dependencies (Constitution › Dépendances)

- **Decision**: `react`, `react-dom`, `react-router`, `vite`, `typescript`, `vitest`,
  `openapi-typescript` (typed API client), `lucide-react` (icons), self-hosted Inter font files —
  all pinned to versions **at least 14 days old** (as for FastAPI). No runtime third-party fetch.
- **Rationale**: the constitution requires new dependencies be justified and pinned; Node is
  build-time only.

## Build pipeline (cto should-fix 6)

- **Decision**: multi-stage Dockerfile — a Node stage builds `web/` into static assets, the runtime
  image copies them and ships **without Node**. CI builds `web/` before the image, so a broken front
  fails CI, not the deploy.

## Model assignment (PO)

- **DeepSeek** for the React shell, Feed and CI; a **Claude model** for the identity/trust code.
