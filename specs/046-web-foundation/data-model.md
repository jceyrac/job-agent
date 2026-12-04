# Data Model — 046 web front foundation (R0)

R0 adds **no storage**. There is no session table, no cookie, and **no change to `core/storage.py`**.

## Allowed Tailscale login (configuration, not user data)

| key | value |
|---|---|
| `login` (Tailscale user login) | `user_id` |

- Lives in `config` (platform) or an env/file, resolved at startup; empty/misconfigured → everyone
  is refused and the reason logged, while bearer-token clients keep working (edge case, FR-004).

## Identity trust (FR-003) — invariant

The `api` service runs `network_mode: host` and binds two sockets; the identity middleware keys the
trust decision off the **local listener port** (`request.scope["server"][1]`):

| listener | bind | reachable by | identity handling |
|---|---|---|---|
| **Edge** | `127.0.0.1:8601` (host loopback) | `tailscale serve` only | **trust** `Tailscale-User-Login`/`Tailscale-User-Name` |
| **Internal** | `:8600` (Docker bridge gateway, e.g. `172.17.0.1`) | `tracker`/`worker`/`agent` via `host.docker.internal` | **strip** both headers → anonymous → 401 |

- On the edge listener the identity maps to `user_id` via the allowed list **on every request**
  (no session). Unknown login → 401/no data (FR-004).
- On the internal listener a forged header is stripped, so the request is anonymous (SC-002).

## CSRF (FR-006)

- State-changing requests identified by Tailscale identity require an `Origin`/`Referer` check
  (same origin `https://<verva>…:8443`). No cookie exists, so the Origin check is the only CSRF
  enforcement (Serve would add the identity to a cross-site-triggered request).

## Scope of the identity request (FR-007)

`read:me`, `write:me`, `tasks:run` — never `tasks:pipeline`, never `ingest`.
