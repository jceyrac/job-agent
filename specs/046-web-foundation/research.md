# Research — 046 web front foundation (R0)

## FR-003 — Tailscale identity trust boundary

- **Decision**: two API listeners, trust keyed by the **local port** (`scope["server"][1]`).
  Edge listener (host-published `127.0.0.1:8601`, tailscale serve's target) **trusts**
  `Tailscale-User-Login`/`Tailscale-User-Name`; internal listener (`http://api:8600`, compose
  network, unpublished) **strips** them before auth.
- **Rationale**: `tailscale serve` already strips client-sent copies of those headers and injects
  its own, so the edge path is authentic. The remaining hole is that the shared `0.0.0.0:8601`
  bind is reachable from the compose network, where peers can forge the headers. Splitting the
  listeners makes trust a property of the socket, not a header. No source-IP sniffing (fragile
  across Docker NAT), no shared secret to inject.
- **Alternatives considered**: (a) trust only `127.0.0.1` client addr — rejected: Docker NAT makes
  the host-published traffic arrive from the bridge gateway, not `127.0.0.1`, so it can't be
  reliably distinguished; (b) a shared secret header added by a proxy — rejected: `tailscale
  serve` cannot inject arbitrary headers.

## Session store

- **Decision**: one new expand-only `sessions` table in SQLite via `JobStorage` (opaque cookie,
  server-side), not signed stateless cookies.
- **Rationale**: matches the spec's Key Entity ("Server-side; the browser holds only an opaque
  cookie"); revocable; 12 h expiry enforced server-side; silent renewal just extends the row.
  Month-end rule applies (Principle XI) — no schema deploy in the last 5 days of the month.
- **Alternatives considered**: signed stateless cookie (HMAC) — no table, but no revocability and
  renewal is awkward; rejected.

## Static serving (FR-001, FR-013)

- **Decision**: the API process serves the built `web/` front as static files at `/`, alongside
  its `/api` routes, behind the single tailnet origin (`https://<verva>…:8443`).
- **Rationale**: no new always-on runtime (the PRD's "its own compose service" is satisfied by a
  build step in the existing `api` image, not a new container); same-origin means no CORS.
- **Alternatives considered**: a separate nginx/static container — rejected: adds a second always-on
  process and CORS/rewrite complexity for no R0 benefit.

## Auth / model assignment

- **Decision (PO)**: **DeepSeek** writes the React shell, the Feed and the CI config; a **Claude
  model** writes the session and identity code (API middleware, cookie/session store, allowed-login
  map, the FR-003 boundary).

## Tailscale facts (verified 2026-12-04, already in spec.md Assumptions)

- `tailscale serve` adds `Tailscale-User-Login`/`Tailscale-User-Name` and strips client-sent copies;
  it does not set them for tagged devices; the backend should listen on localhost only. Jean's
  phone and Mac are user (untagged) devices.
