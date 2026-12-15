"""Master CV API (spec 052): read routes (T013); write routes are added in T021."""
from __future__ import annotations

import copy
import json
import os
import sqlite3

import pytest

from core import master_cv as mc
from core.storage import JobStorage

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")
SENTINEL = "SENTINEL-052"


def _legacy():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def _hdr(api_env, scopes=("read:me",), **kw):
    return {"Authorization": f"Bearer {api_env.make_token(list(scopes), **kw)}"}


@pytest.fixture
def imported(api_env):
    """user-a has version 1 (import) and version 2 (an edited save)."""
    content = mc.from_legacy(_legacy())
    api_env.db.import_master_cv(content)
    edited = copy.deepcopy(api_env.db.get_master_cv()["content"])
    edited["title"] = "Edited title"
    api_env.db.save_master_cv(1, edited, "app")
    return api_env


def test_404_before_the_import(api_env):
    r = api_env.client.get("/v1/me/master-cv", headers=_hdr(api_env))
    assert r.status_code == 404 and r.json() == {"error": "not_found", "message": "No master CV"}
    assert api_env.client.get("/v1/me/master-cv/versions", headers=_hdr(api_env)).json() == {"items": [], "total": 0}
    assert api_env.client.get("/v1/me/master-cv/versions/1", headers=_hdr(api_env)).status_code == 404


def test_current_shape(imported):
    r = imported.client.get("/v1/me/master-cv", headers=_hdr(imported))
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"version", "created_at", "author", "summary", "export_sha256", "content"}
    assert d["version"] == 2 and d["author"] == "app" and d["summary"]
    assert d["content"]["title"] == "Edited title"
    assert d["export_sha256"] == mc.export_sha256(d["content"])
    assert d["content"]["roles"][0]["id"]                      # stable ids present


def test_versions_list_newest_first_without_content(imported):
    d = imported.client.get("/v1/me/master-cv/versions", headers=_hdr(imported)).json()
    assert d["total"] == 2
    assert [i["version"] for i in d["items"]] == [2, 1]
    assert [i["author"] for i in d["items"]] == ["app", "migration"]
    for i in d["items"]:
        assert set(i) == {"version", "created_at", "author", "summary", "size_bytes"}


def test_pinned_version_is_immutable(imported):
    r1 = imported.client.get("/v1/me/master-cv/versions/1", headers=_hdr(imported))
    assert r1.status_code == 200 and r1.json()["version"] == 1
    assert r1.json()["content"]["title"] != "Edited title"
    edited = copy.deepcopy(imported.db.get_master_cv()["content"])
    edited["title"] = "Third"
    imported.db.save_master_cv(2, edited, "app")
    assert imported.client.get("/v1/me/master-cv/versions/1", headers=_hdr(imported)).json() == r1.json()
    assert imported.client.get("/v1/me/master-cv/versions/99", headers=_hdr(imported)).status_code == 404


def test_403_without_read_me(imported):
    h = _hdr(imported, ["write:catalogue"])
    for path in ("/v1/me/master-cv", "/v1/me/master-cv/versions", "/v1/me/master-cv/versions/1"):
        assert imported.client.get(path, headers=h).status_code == 403
    assert imported.client.get("/v1/me/master-cv").status_code == 401


def test_other_user_sees_nothing(imported):
    conn = sqlite3.connect(imported.path)
    conn.execute("INSERT INTO users (id, display_name, created_at) VALUES ('user-b', 'B', '2026-01-01')")
    conn.commit()
    conn.close()
    h = _hdr(imported, user_id="user-b")
    assert imported.client.get("/v1/me/master-cv", headers=h).status_code == 404
    assert imported.client.get("/v1/me/master-cv/versions/1", headers=h).status_code == 404
    assert imported.client.get("/v1/me/master-cv/versions", headers=h).json()["total"] == 0


def test_reads_never_log_content(imported, api_log_stream):
    imported.db.get_master_cv()
    imported.client.get("/v1/me/master-cv", headers=_hdr(imported))
    imported.client.get("/v1/me/master-cv/versions/1", headers=_hdr(imported))
    assert SENTINEL not in api_log_stream.getvalue() and "Role Title" not in api_log_stream.getvalue()
