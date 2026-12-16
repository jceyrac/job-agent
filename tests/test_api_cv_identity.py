"""CV identity API (spec 054, T011): read routes for the agent; personal data never logged or echoed."""
import json
import os
import sqlite3

import pytest

from core import cv_identity as ci

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "cv_identity")
SENTINEL = "SENTINEL-054-IDENTITY"


def _hdr(api_env, scopes=("read:me",), **kw):
    return {"Authorization": f"Bearer {api_env.make_token(list(scopes), **kw)}"}


@pytest.fixture
def content():
    with open(os.path.join(FIX, "identity.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def photo():
    with open(os.path.join(FIX, "photo.png"), "rb") as f:
        return f.read()


@pytest.fixture
def imported(api_env, content, photo):
    c = json.loads(json.dumps(content))
    c["full_name"] = SENTINEL
    api_env.db.import_cv_identity(c, photo)
    return api_env


def test_404_before_the_import(api_env):
    r = api_env.client.get("/v1/me/cv-identity", headers=_hdr(api_env))
    assert r.status_code == 404 and r.json() == {"error": "not_found", "message": "No CV identity"}
    assert api_env.client.get("/v1/me/cv-identity/photo", headers=_hdr(api_env)).status_code == 404


def test_requires_read_me(imported):
    assert imported.client.get("/v1/me/cv-identity").status_code == 401
    no_scope = _hdr(imported, ["read:catalogue"])
    assert imported.client.get("/v1/me/cv-identity", headers=no_scope).status_code == 403
    assert imported.client.get("/v1/me/cv-identity/photo", headers=no_scope).status_code == 403


def test_shape(imported, photo):
    r = imported.client.get("/v1/me/cv-identity", headers=_hdr(imported))
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"version", "content", "content_sha256", "photo_sha256"}
    assert d["version"] == 1 and d["content"]["full_name"] == SENTINEL
    assert d["content_sha256"] == ci.content_sha256(d["content"])
    assert d["photo_sha256"] == ci.photo_sha256(photo)


def test_photo_is_a_png_and_not_cached(imported, photo):
    r = imported.client.get("/v1/me/cv-identity/photo", headers=_hdr(imported))
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.content == photo
    assert "no-store" in r.headers["cache-control"]


def test_no_photo_is_404_for_the_photo_route_only(api_env, content):
    api_env.db.import_cv_identity(content, None)
    assert api_env.client.get("/v1/me/cv-identity", headers=_hdr(api_env)).status_code == 200
    assert api_env.client.get("/v1/me/cv-identity/photo", headers=_hdr(api_env)).status_code == 404


def test_other_user_sees_nothing(imported):
    conn = sqlite3.connect(imported.path)
    conn.execute("INSERT INTO users (id, display_name, created_at) VALUES ('user-b', 'B', '2026-01-01')")
    conn.commit()
    conn.close()
    h = _hdr(imported, user_id="user-b")
    assert imported.client.get("/v1/me/cv-identity", headers=h).status_code == 404
    assert imported.client.get("/v1/me/cv-identity/photo", headers=h).status_code == 404


def test_reads_never_log_values(imported, api_log_stream):
    imported.client.get("/v1/me/cv-identity", headers=_hdr(imported))
    imported.client.get("/v1/me/cv-identity/photo", headers=_hdr(imported))
    imported.client.get("/v1/me/cv-identity", headers=_hdr(imported, ["read:catalogue"]))
    assert SENTINEL not in api_log_stream.getvalue()


def test_error_bodies_never_echo_values(imported):
    r = imported.client.get("/v1/me/cv-identity", headers=_hdr(imported, ["read:catalogue"]))
    assert SENTINEL not in r.text
