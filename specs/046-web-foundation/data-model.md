# Data Model — 046 web front foundation (R0)

## `sessions` table (new, expand-only — via `JobStorage`)

The browser holds only an opaque cookie; the row is the server-side session.

| column | type | notes |
|---|---|---|
| `id` | text (opaque, 256-bit random) | the cookie value |
| `user_id` | text | the signed-in user (Principle III/X) |
| `tailscale_login` | text | the `Tailscale-User-Login` the session came from (audit) |
| `created_at` | timestamp | |
| `expires_at` | timestamp | 12 h after creation/refresh |
| `scopes` | text | JSON list — user-space read/write + `tasks:run` only (FR-007) |

- Silent renewal: on a valid request before expiry, bump `expires_at` (+12 h) without a round trip.
- Session cookie: `HttpOnly`, `Secure`, `SameSite=Strict` (or `Lax` + Origin check), path `/`.
- No API secret or token is ever stored in the cookie or in `localStorage` (FR-005).

## Allowed Tailscale login (configuration, not user data)

| key | value |
|---|---|
| `login` (Tailscale user login) | `user_id` |

- Lives in `config` (platform) or an env/file, resolved at startup; empty/misconfigured → everyone
  refused and the reason logged, while bearer-token clients keep working (edge case, FR-004).

## Identity trust (FR-003) — invariant

- Edge listener (host-published `127.0.0.1:8601`): `Tailscale-User-Login`/`Tailscale-User-Name` are
  **trusted**.
- Internal listener (`http://api:8600`, compose only): both headers are **stripped** before auth.
- The middleware keys the decision off `request.scope["server"][1]` (the local port). A forged
  header on the internal port is anonymous → `401` on `/v1/me`, no session minted (SC-002).

## CSRF (FR-006)

- State-changing requests authenticated by the session cookie require an `Origin`/`Referer` check
  (same origin `https://<verva>…:8443`) or a CSRF token. `SameSite=Strict` is the first line of
  defence; the Origin check is the enforcement (the PRD/cookie plan requires it the moment
  sessions are introduced).

## Scope of the browser session (FR-007)

`read:me`, `write:me`, `tasks:run` — never `tasks:pipeline`, never `ingest`.
