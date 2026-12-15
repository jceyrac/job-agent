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


# ═══ T021 — PUT /v1/me/master-cv (US2, cto S4/S5/S7) ═════════════════════════

def _put(api_env, based_on, content, headers=None):
    return api_env.client.put("/v1/me/master-cv", json={"based_on": based_on, "content": content},
                              headers=headers or _hdr(api_env, ["read:me", "write:me"]))


def _current(api_env):
    return api_env.db.get_master_cv()


def test_put_creates_a_new_version_authored_by_app(imported):
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    c["roles"][0]["bullets"][0]["text"] = "Rewrote this bullet."
    r = _put(imported, cur["version"], c)
    assert r.status_code == 200
    d = r.json()
    assert d["version"] == cur["version"] + 1 and d["author"] == "app"
    assert "Rewrote" not in d["summary"] and any(ch.isdigit() for ch in d["summary"])
    assert imported.client.get("/v1/me/master-cv", headers=_hdr(imported)).json()["version"] == d["version"]


def test_identical_content_is_a_noop_even_with_a_stale_based_on(imported):
    cur = _current(imported)
    r = _put(imported, 1, cur["content"])                    # stale based_on, same content
    assert r.status_code == 200 and r.json()["version"] == cur["version"]
    assert len(imported.db.list_master_cv_versions()) == cur["version"]


def test_stale_based_on_with_changed_content_is_409_and_writes_nothing(imported):
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    c["title"] = "Mine"
    r = _put(imported, 1, c)
    assert r.status_code == 409
    assert r.json() == {"error": "conflict", "message": "master changed elsewhere",
                        "current_version": cur["version"]}
    assert _current(imported)["version"] == cur["version"]


def test_invalid_content_is_422_with_paths_and_no_echo(imported):
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    c["profile"] = f"Led {SENTINEL} — and more"          # em dash
    c["roles"][0]["dates"] = "sometime"
    r = _put(imported, cur["version"], c)
    assert r.status_code == 422
    d = r.json()
    assert d["error"] == "validation_error" and d["message"] == "invalid master CV"
    assert {e["path"] for e in d["errors"]} >= {"profile", "roles[0].dates"}
    assert all(set(e) == {"path", "message"} for e in d["errors"])
    assert SENTINEL not in r.text and "sometime" not in r.text
    assert _current(imported)["version"] == cur["version"]


def test_order_of_checks_conflict_before_validation(imported):
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    c["profile"] = "bad — dash"
    assert _put(imported, 1, c).status_code == 409           # stale beats invalid


def test_write_needs_write_me_and_no_new_scope_exists(imported):
    cur = _current(imported)
    assert _put(imported, cur["version"], cur["content"], headers=_hdr(imported, ["read:me"])).status_code == 403
    assert imported.client.put("/v1/me/master-cv", json={"based_on": 1, "content": {}}).status_code == 401
    from core.storage import API_TOKEN_SCOPES
    assert set(API_TOKEN_SCOPES) == {"read:catalogue", "read:me", "write:me", "write:catalogue",
                               "tasks:run", "tasks:pipeline", "ingest"}


def test_sentinel_never_reaches_logs_or_the_summary(imported, api_log_stream, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    c["roles"][0]["bullets"][0]["text"] = f"Shipped {SENTINEL} to 3 teams."
    ok = _put(imported, cur["version"], c)
    assert ok.status_code == 200 and SENTINEL not in ok.json()["summary"]
    bad = copy.deepcopy(ok.json()["content"])
    bad["profile"] = f"{SENTINEL} — x"
    assert _put(imported, ok.json()["version"], bad).status_code == 422
    blob = api_log_stream.getvalue() + caplog.text
    assert SENTINEL not in blob
    line = [l for l in api_log_stream.getvalue().splitlines() if "route=PUT /v1/me/master-cv" in l]
    assert len(line) == 1 and "resource_id=%d" % ok.json()["version"] in line[0] and "status=200" in line[0]


def test_application_put_accepts_and_returns_master_version_and_omitting_never_nulls(api_env):
    h = _hdr(api_env, ["read:me", "write:me"])
    body = {"analysis": "a", "cover_letter": "c", "master_version": 3}
    r = api_env.client.put("/v1/me/jobs/job-1/application", json=body, headers=h)
    assert r.status_code == 200 and r.json()["master_version"] == 3
    r2 = api_env.client.put("/v1/me/jobs/job-1/application", json={"analysis": "a2", "cover_letter": "c2"}, headers=h)
    assert r2.status_code == 200 and r2.json()["master_version"] == 3
    assert api_env.client.get("/v1/me/jobs/job-1", headers=h).json()["application"]["master_version"] == 3


def test_a_new_role_without_ids_is_saved_with_server_filled_ids_and_same_validation(imported):
    cur = _current(imported)
    c = copy.deepcopy(cur["content"])
    n = len(c["roles"])
    c["roles"].append({"title": "New role", "dates": "2026 – Present", "sub": "New Co, Zurich",
                       "bullets": [{"text": "Started well.", "use": "always"}]})
    r = _put(imported, cur["version"], c)
    assert r.status_code == 200
    role = r.json()["content"]["roles"][n]
    assert role["id"] and role["bullets"][0]["id"]
    ids = [x["id"] for x in r.json()["content"]["roles"]]
    assert len(set(ids)) == len(ids)
    # the same validation applies to an empty added role
    bad = copy.deepcopy(r.json()["content"])
    bad["roles"].append({"title": "", "dates": "", "sub": "", "bullets": []})
    rr = _put(imported, r.json()["version"], bad)
    assert rr.status_code == 422
    assert {e["path"] for e in rr.json()["errors"]} >= {f"roles[{n + 1}].title", f"roles[{n + 1}].dates", f"roles[{n + 1}].sub"}
