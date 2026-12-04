"""api/identity.py — Tailscale identity auth (spec 046, FR-002..FR-007).

The web front is signed in from the device's Tailscale identity on every request —
no password, no token, no session store. `tailscale serve` adds
`Tailscale-User-Login` / `Tailscale-User-Name` to the requests it proxies and strips
any client-sent copy, so those headers are authentic *only* on the tailscale-serve path.

FR-003: the identity headers are trusted **only** on the edge listener(s). The trust
decision is **default-deny** — keyed by the local listener port, with the edge port(s)
as the only allow-list (R2). Any other port (the internal listener, staging, a future
listener) strips the headers before auth.
"""

import json
import logging
import os

logger = logging.getLogger("api.identity")

# Identity scopes (FR-007): user-space read/write + tasks:run. Never `tasks:pipeline`
# or `ingest` — those are catalogue-wide and stay bearer-only.
IDENTITY_SCOPES = ["read:me", "write:me", "tasks:run"]

# Edge listener ports (FR-003): the only ports that trust the identity headers.
# Default-deny — every other port strips them (R2).
_EDGE_PORTS = {int(p) for p in os.environ.get("TAILSCALE_EDGE_PORTS", "8601").split(",") if p.strip()}

# Allowed browser origins for the Origin check (R4). `tailscale serve` may rewrite the
# Host header to the backend address, so we compare against an explicit allow-list,
# never the Host.
_WEB_ALLOWED_ORIGINS = {
    o.strip().rstrip("/")
    for o in os.environ.get("WEB_ALLOWED_ORIGINS", "https://verva.taild1340b.ts.net:8443").split(",")
    if o.strip()
}

_IDENTITY_HEADERS = ("tailscale-user-login", "tailscale-user-name")


def allowed_logins() -> dict[str, str]:
    """`Tailscale-User-Login` → `user_id`, from `TAILSCALE_ALLOWED_USERS` (JSON).

    Configuration, not user data (FR-004). Empty/misconfigured → everyone refused.
    """
    raw = os.environ.get("TAILSCALE_ALLOWED_USERS", "{}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k).strip().lower(): str(v) for k, v in data.items() if str(k).strip()}


def resolve_identity(login: str) -> str | None:
    """Map a Tailscale login to a `user_id`, else None (unknown login, FR-004)."""
    return allowed_logins().get((login or "").strip().lower())


def strip_identity_headers(headers: list, port: int) -> list:
    """Strip the identity headers unless the request arrived on an edge listener port.

    Default-deny (R2): only `_EDGE_PORTS` trust the headers. Case-insensitive, removes
    **all** duplicates — a forged header with odd casing or repeated headers cannot
    survive on any non-edge port.
    """
    if port in _EDGE_PORTS:
        return headers
    return [h for h in headers if h[0].decode("latin-1").lower() not in _IDENTITY_HEADERS]


def _get_header(scope: dict, name: str) -> str | None:
    target = name.lower().encode("latin-1")
    for h_name, h_value in scope.get("headers", []):
        if h_name.lower() == target:
            return h_value.decode("latin-1")
    return None


def _same_origin(scope: dict) -> bool:
    """True when the request has no cross-site Origin (FR-006, R4)."""
    origin = _get_header(scope, "origin")
    if not origin:
        return True  # non-browser (curl/scripts) — no Origin header
    return origin.rstrip("/") in _WEB_ALLOWED_ORIGINS


async def _reject(send, status: int, message: str) -> None:
    body = json.dumps(
        {"error": "forbidden" if status == 403 else "unauthorized", "message": message}
    ).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


class IdentityTrustMiddleware:
    """Pure ASGI middleware — strip identity headers unless on an edge port (FR-003).

    Pure ASGI (not `BaseHTTPMiddleware`) so streaming (SSE) responses pass through
    unwrapped (R5). The filtering is delegated to `strip_identity_headers` (R3).
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            port = scope.get("server", (None, None))[1]
            scope["headers"] = strip_identity_headers(scope.get("headers", []), port)
        await self.app(scope, receive, send)


class OriginCheckMiddleware:
    """Pure ASGI middleware — reject cross-site state-changing requests (FR-006, R5).

    `tailscale serve` adds the identity to any request the browser sends, including one
    triggered by another site. A state-changing request whose Origin is not in the
    allow-list — and carries no bearer token — is rejected.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope.get("method") in ("POST", "PUT", "PATCH", "DELETE")
            and not (_get_header(scope, "authorization") or "").lower().startswith("bearer ")
            and not _same_origin(scope)
        ):
            await _reject(send, 403, "Cross-origin request rejected")
            return
        await self.app(scope, receive, send)
