"""tests/test_identity.py — Tailscale identity auth (spec 046, FR-002..FR-007).

Hostile cases + the FR-003 regression test. The trust boundary is keyed by the
listener port: on the internal listener the identity headers are stripped, so a
forged header is ignored; on the edge listener (tailscale serve) they are trusted.
"""

import json

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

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

    return app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TAILSCALE_ALLOWED_USERS", json.dumps({"jean@example.com": "user-1"}))
    return TestClient(_app())


# ── FR-003: forged header on the internal listener is stripped ──────────────

def test_forged_header_stripped_on_internal_port():
    headers = [(b"tailscale-user-login", b"forged@example.com"), (b"tailscale-user-name", b"X")]
    assert strip_identity_headers(headers, 8600) == []        # internal → stripped
    assert strip_identity_headers(headers, 8601) == headers   # edge → kept (Serve's)


def test_odd_casing_and_duplicates_stripped():
    headers = [
        (b"TAILSCALE-USER-LOGIN", b"a@x"),
        (b"tailscale-user-login", b"b@x"),
        (b"Tailscale-User-Login", b"c@x"),
        (b"tailscale-user-name", b"n"),
        (b"X-Other", b"keep"),
    ]
    assert strip_identity_headers(headers, 8600) == [(b"X-Other", b"keep")]


def test_resolve_identity_allowlist(monkeypatch):
    monkeypatch.setenv("TAILSCALE_ALLOWED_USERS", json.dumps({"jean@example.com": "user-1"}))
    assert resolve_identity("Jean@Example.COM") == "user-1"  # case-insensitive
    assert resolve_identity("stranger@example.com") is None


# ── edge-listener auth (header survives the middleware) ─────────────────────

def test_identity_signed_in(client):
    r = client.get("/whoami", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 200
    body = r.json()
    assert body["user_id"] == "user-1"
    assert body["scopes"] == IDENTITY_SCOPES
    assert body["token_id"] == "identity"


def test_edge_listener_without_identity_is_401(client):
    assert client.get("/whoami").status_code == 401


def test_identity_not_on_allowlist_is_401(client):
    r = client.get("/whoami", headers={"Tailscale-User-Login": "stranger@example.com"})
    assert r.status_code == 401


def test_bearer_wins_over_identity_and_keeps_scopes(client):
    r = client.get("/whoami", headers={
        "Authorization": "Bearer secret-token",
        "Tailscale-User-Login": "jean@example.com",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["token_id"] == "tok"            # bearer path, not identity
    assert body["scopes"] == BEARER_SCOPES      # bearer's own scopes, incl. pipeline/ingest


def test_identity_cannot_reach_pipeline_route(client):
    r = client.get("/pipeline", headers={"Tailscale-User-Login": "jean@example.com"})
    assert r.status_code == 403


# ── FR-006: cross-site state-changing request is rejected ───────────────────

def test_cross_origin_post_is_403(client):
    r = client.post("/change", headers={
        "Tailscale-User-Login": "jean@example.com",
        "Origin": "https://evil.example.com",
        "Host": "verva.taild1340b.ts.net:8443",
    })
    assert r.status_code == 403


def test_same_origin_post_allowed(client):
    r = client.post("/change", headers={
        "Tailscale-User-Login": "jean@example.com",
        "Origin": "https://verva.taild1340b.ts.net:8443",
        "Host": "verva.taild1340b.ts.net:8443",
    })
    assert r.status_code == 200
