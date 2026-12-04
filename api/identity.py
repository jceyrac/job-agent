"""api/identity.py — Tailscale identity auth (spec 046, FR-002..FR-007).

The web front is signed in from the device's Tailscale identity on every request —
no password, no token, no session store. `tailscale serve` adds
`Tailscale-User-Login` / `Tailscale-User-Name` to the requests it proxies and strips
any client-sent copy, so those headers are authentic *only* on the tailscale-serve path.

FR-003: the identity headers are trusted **only** on the edge listener. The `api`
service runs on the host network and binds two sockets — the edge listener
(`127.0.0.1:8601`, `tailscale serve`'s only target) and the internal listener (the
Docker bridge gateway `:8600`, for the tracker/worker/agent). `IdentityTrustMiddleware`
strips the two headers on the internal listener, so a forged header from any container
is ignored. The trust decision is keyed by the local listener port.
"""

import json
import logging
import os
from urllib.parse import urlparse

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger("api.identity")

# Identity scopes (FR-007): user-space read/write + tasks:run. Never `tasks:pipeline`
# or `ingest` — those are catalogue-wide and stay bearer-only.
IDENTITY_SCOPES = ["read:me", "write:me", "tasks:run"]

# Listener ports (FR-003), overridable for tests/staging.
_EDGE_PORTS = {int(p) for p in os.environ.get("TAILSCALE_EDGE_PORTS", "8601").split(",") if p.strip()}
_INTERNAL_PORTS = {int(p) for p in os.environ.get("TAILSCALE_INTERNAL_PORTS", "8600").split(",") if p.strip()}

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
    """Return the header list with identity headers removed when `port` is internal.

    Case-insensitive and removes **all** duplicates — a forged header with odd casing
    or repeated headers cannot survive on the internal listener (FR-003).
    """
    if port not in _INTERNAL_PORTS:
        return headers
    return [h for h in headers if h[0].decode("latin-1").lower() not in _IDENTITY_HEADERS]


class IdentityTrustMiddleware(BaseHTTPMiddleware):
    """Strip the Tailscale identity headers on the internal listener (FR-003)."""

    async def dispatch(self, request: Request, call_next):
        port = request.scope.get("server", (None, None))[1]
        if port in _INTERNAL_PORTS:
            request.scope["headers"] = [
                h for h in request.scope.get("headers", [])
                if h[0].decode("latin-1").lower() not in _IDENTITY_HEADERS
            ]
        return await call_next(request)


def _same_origin(request: Request) -> bool:
    """True when the request has no cross-site Origin (FR-006)."""
    origin = request.headers.get("Origin")
    if not origin:
        return True  # non-browser (curl/scripts) — no Origin header
    host = request.headers.get("Host", "")
    try:
        return urlparse(origin).netloc == host
    except ValueError:
        return False


class OriginCheckMiddleware(BaseHTTPMiddleware):
    """Reject cross-site state-changing requests (FR-006).

    `tailscale serve` adds the identity to any request the browser sends, including
    one triggered by another site. A state-changing request that carries an `Origin`
    differing from the `Host` — and no bearer token (which is how the browser reaches
    the API) — is rejected.
    """

    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            has_bearer = (request.headers.get("Authorization") or "").startswith("Bearer ")
            if not has_bearer and not _same_origin(request):
                return JSONResponse(
                    status_code=403,
                    content={"error": "forbidden", "message": "Cross-origin request rejected"},
                )
        return await call_next(request)
