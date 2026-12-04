"""tests/test_identity.py — Tailscale identity auth (spec 046, FR-002..FR-007).

Hostile cases + the FR-003 regression test. Trust is default-deny, keyed by the
listener port (R2): only the edge port(s) trust the Tailscale identity headers; every
other port (internal, unlisted) strips them before auth.
"""

import json

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from starlette.responses import StreamingResponse

from api.deps import AuthContext, get_current_user, get_db, tasks_pipeline
from api.identity import (
    IDENTITY_SCOPES,
    IdentityTrustMiddleware,
    OriginCheckMiddleware,
    resolve_identity,
    strip_identity_headers,
)

BEARER_SCOPES = ["read:me", "write:me", "tasks:run", "tasks:pipeline", "ingest"]


class _FakeDB:
    """Minimal stand-in for JobStorage — only the bearer-token accessor is used."""

    def __init__(self, scopes):
        self._scopes = scopes

    def resolve_api_token(self, token):
        return {"id": "tok", "user_id": "user-1", "scopes": self._scopes,
                "revoked_at": None, "expires_at": None}

    def touch_api_token(self, token_id):
        pass


def _app(db=None):
    app = FastAPI()
    app.add_middleware(IdentityTrustMiddleware)
    app.add_middleware(OriginCheckMiddleware)
    app.dependency_overrides[get_db] = lambda: db or _FakeDB(BEARER_SCOPES)

    @app.get("/whoami")
    def whoami(user: AuthContext = Depends(get_current_user)):
        return {"user_id": user.user_id, "scopes": user.scopes, "token_id": user.token_id}

    @app.get("/pipeline")
    def pipeline(user: AuthContext = Depends(tasks_pipeline)):
        return {"ok": True}

    @app.post("/change")
    def change(user: AuthContext = Depends(get_current_user)):
        return {"ok": True}

    @app.get("/stream")
    async def stream():
        async def gen():
            yield "data: one\n\n"
            yield "data: two\n\n"
        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("TAILSCALE_ALLOWED_USERS", json.dumps({"jean@example.com": "user-1"}))
    return _app()


# `base_url` sets `scope["server"]` (host, port), which is what the middleware keys
# the trust decision off. 8601 = edge (trust), 8600 = internal, 9999 = unlisted.
def _client(app, port):
    return TestClient(app, base_url=f"http://verva:{port}")


# ── FR-003 + R2: default-deny trust ─────────────────────────────────────────

def test_strip_default_deny():
    headers = [(b"tailscale-user-login", b"forged@example.com")]
    assert strip_identity_headers(headers, 8601) == headers  # edge → trusted
    assert strip_identity_headers(headers, 8600) == []        # internal → stripped
    assert strip_identity_headers(headers, 9999) == []        # unlisted → stripped (R2)


def test_odd_casing_and_duplicates_stripped():
    headers = [
        (b"TAILSCALE-USER-LOGIN", b"a@x"),
        (b"tailscale-user-login", b"b@x"),
        (b"Tailscale-User-Login", b"c@x"),
        (b"X-Other", b"keep"),
    ]
    assert strip_identity_headers(headers, 8600) == [(b"X-Other", b"keep")]


def test_resolve_identity_allowlist(monkeypatch):
    monkeypatch.setenv("TAILSCALE_ALLOWED_USERS", json.dumps({"jean@example.com": "user-1"}))
    assert resolve_identity("Jean@Example.COM") == "user-1"  # case-insensitive
    assert resolve_identity("stranger@example.com") is None


# ── app-level (R3): the real path through the middlewares ───────────────────

def test_forged_header_on_internal_returns_401(app):
    r = _client(app, 8600).get("/whoami", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 401


def test_forged_header_on_unlisted_port_returns_401(app):
    r = _client(app, 9999).get("/whoami", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 401


def test_identity_on_edge_returns_200(app):
    r = _client(app, 8601).get("/whoami", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 200
    data = r.json()
    assert data["user_id"] == "user-1"
    assert data["scopes"] == IDENTITY_SCOPES


def test_edge_without_identity_is_401(app):
    assert _client(app, 8601).get("/whoami").status_code == 401


def test_identity_not_on_allowlist_is_401(app):
    r = _client(app, 8601).get("/whoami", headers={"Tailscale-User-Login": "stranger@example.com"})
    assert r.status_code == 401


def test_bearer_wins_over_identity(app):
    r = _client(app, 8601).get("/whoami", headers={
        "Authorization": "Bearer secret-token",
        "Tailscale-User-Login": "jean@example.com",
    })
    assert r.status_code == 200
    data = r.json()
    assert data["token_id"] == "tok"
    assert data["scopes"] == BEARER_SCOPES


def test_identity_cannot_reach_pipeline(app):
    r = _client(app, 8601).get("/pipeline", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 403


# ── FR-006 + R4: Origin allow-list ──────────────────────────────────────────

def test_cross_origin_post_is_403(app):
    r = _client(app, 8601).post("/change", headers={
        "Tailscale-User-Login": "jean@example.com",
        "Origin": "https://evil.example.com",
    })
    assert r.status_code == 403


def test_allowed_origin_post_ok(app):
    r = _client(app, 8601).post("/change", headers={
        "Tailscale-User-Login": "jean@example.com",
        "Origin": "https://verva.taild1340b.ts.net:8443",
    })
    assert r.status_code == 200


# ── R5: SSE streams through the pure-ASGI middlewares ───────────────────────

def test_sse_streams_through_middlewares(app):
    r = _client(app, 8601).get("/stream")
    assert r.status_code == 200
    assert "data: one" in r.text and "data: two" in r.text


def test_cross_origin_post_with_bearer_not_rejected(app):
    # F2: the bearer exemption must match "Bearer …" (capitalized), not just "bearer ".
    r = _client(app, 8601).post("/change", headers={
        "Authorization": "Bearer secret-token",
        "Origin": "https://evil.example.com",
    })
    assert r.status_code == 200


def test_real_app_wiring_forged_401_edge_200(api_env, monkeypatch):
    # F1: exercise the real create_app() wiring (api/main.py middlewares), not the
    # test-only app — deleting the add_middleware lines must fail this test.
    monkeypatch.setenv("TAILSCALE_ALLOWED_USERS", json.dumps({"jean@example.com": "user-a"}))
    internal = TestClient(api_env.app, base_url="http://verva:8600")
    assert internal.get("/v1/me", headers={"Tailscale-User-Login": "jean@example.com"}).status_code == 401
    edge = TestClient(api_env.app, base_url="http://verva:8601")
    assert edge.get("/v1/me", headers={"Tailscale-User-Login": "jean@example.com"}).status_code == 200
