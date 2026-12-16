"""Prepare API (spec 054, T032): start a run, read its state, the list badge, the /me flag.

The review part (versions, pages, approve, revise) is added in T045; fix/stop/retry in T038.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from core import master_cv as mc

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
SENT = "SENTINEL-054-DIRECTIONS"


def hdr(api_env, scopes=("read:me", "write:me", "tasks:run")):
    return {"Authorization": f"Bearer {api_env.make_token(list(scopes))}"}


def prep(api_env, job="job-2", body=None, scopes=("read:me", "write:me", "tasks:run")):
    return api_env.client.post(f"/v1/me/jobs/{job}/prepare", json=body if body is not None else {},
                               headers=hdr(api_env, scopes))


@pytest.fixture
def ready(api_env):
    """The feature on, a usable master CV and a CV identity imported."""
    api_env.db.set_config("cv_prepare_enabled", "true")
    with open(os.path.join(FIX, "master_cv", "legacy_master.json"), encoding="utf-8") as f:
        api_env.db.import_master_cv(mc.from_legacy(json.load(f)))
    with open(os.path.join(FIX, "cv_identity", "identity.json"), encoding="utf-8") as f:
        ident = json.load(f)
    with open(os.path.join(FIX, "cv_identity", "photo.png"), "rb") as f:
        api_env.db.import_cv_identity(ident, f.read())
    return api_env


# ── POST /jobs/{id}/prepare ─────────────────────────────────────────────────

def test_a_new_run_is_202_with_one_cv_prepare_task(ready):
    r = prep(ready, body={"directions": "emphasise payments"})
    assert r.status_code == 202
    run = r.json()["run"]
    assert run["status"] == "queued" and run["job_id"] == "job-2" and run["gate"] is None
    assert run["directions"] == "emphasise payments" and run["master_version"] == 1
    tasks = ready.db.list_tasks(type="cv_prepare")[0]
    assert len(tasks) == 1 and tasks[0]["params"] == {"run_id": run["id"]}


def test_a_new_job_moves_to_queued(ready):
    assert (ready.db.get_job_for_prepare("job-2") or {}).get("status") == "new"
    prep(ready)
    assert ready.db.get_job_for_prepare("job-2")["status"] == "queued"


def test_a_second_start_returns_the_active_run_and_no_second_task(ready):
    first = prep(ready).json()["run"]
    r = prep(ready)
    assert r.status_code == 200
    assert r.json() == {"run": first, "already_running": True}
    assert len(ready.db.list_tasks(type="cv_prepare")[0]) == 1


@pytest.mark.parametrize("setup,code", [
    ("disabled", "prepare_disabled"), ("no_master", "no_master"), ("no_identity", "no_identity")])
def test_a_missing_prerequisite_is_409_in_plain_words(ready, setup, code):
    if setup == "disabled":
        ready.db.set_config("cv_prepare_enabled", "false")
    elif setup == "no_master":
        with ready.db._conn() as c:
            c.execute("DELETE FROM master_cv_versions")
    else:
        with ready.db._conn() as c:
            c.execute("DELETE FROM cv_identity")
    r = prep(ready, body={"directions": SENT})
    assert r.status_code == 409 and r.json()["error"] == code
    assert SENT not in r.text and r.json()["message"]
    assert ready.db.list_tasks(type="cv_prepare")[0] == []


def test_an_unknown_job_is_404(ready):
    assert prep(ready, job="nope").status_code == 404


def test_directions_over_2000_are_422_and_not_echoed(ready):
    r = prep(ready, body={"directions": SENT + "x" * 2000})
    assert r.status_code == 422 and SENT not in r.text


def test_both_scopes_are_required(ready):
    assert prep(ready, scopes=("read:me", "write:me")).status_code == 403
    assert prep(ready, scopes=("read:me", "tasks:run")).status_code == 403
    assert ready.client.post("/v1/me/jobs/job-2/prepare", json={}).status_code == 401


def test_a_blank_title_creates_the_run_in_needs_you_with_no_task(ready):
    with ready.db._conn() as c:
        c.execute("UPDATE jobs SET title = '' WHERE id = 'job-2'")
    r = prep(ready)
    assert r.status_code == 202
    run = r.json()["run"]
    assert run["status"] == "needs_you" and run["gate"] == {"kind": "fix", "seq": 1, "fields": ["title"]}
    assert ready.db.list_tasks(type="cv_prepare")[0] == []


def test_a_blank_company_names_company(ready):
    with ready.db._conn() as c:
        c.execute("UPDATE jobs SET company = '' WHERE id = 'job-2'")
    assert prep(ready).json()["run"]["gate"]["fields"] == ["company"]


# ── GET /jobs/{id}/preparation ──────────────────────────────────────────────

def test_no_run_yet(ready):
    r = ready.client.get("/v1/me/jobs/job-2/preparation", headers=hdr(ready))
    assert r.status_code == 200
    assert r.json() == {"run": None, "versions": [], "approved_version": None, "service": "down"}


def test_the_shape_of_a_run_with_a_version(ready):
    run = prep(ready).json()["run"]
    ready.db.transition_application_run(run["id"], "running")
    ready.db.add_application_version(
        "job-2", run_id=run["id"], trigger="first", notes=None, master_version=1, identity_version=1,
        page_count=2, rel_dir="cv_versions/x/job-2/v1", pdf_sha256="a" * 64, docx_sha256="b" * 64,
        pdf_size=10, docx_size=11, lint_failed=["pages"], critique_unresolved=True,
        summary={"master_version": 1, "secret": SENT})
    ready.db.set_cv_worker_heartbeat(datetime.now(timezone.utc).isoformat())
    d = ready.client.get("/v1/me/jobs/job-2/preparation", headers=hdr(ready)).json()
    assert d["run"]["id"] == run["id"] and d["service"] == "ok" and d["approved_version"] is None
    v = d["versions"][0]
    assert set(v) == {"version", "trigger", "notes", "master_version", "identity_version", "created_at",
                      "approved", "lint_failed", "critique_unresolved", "pdf_size", "docx_size",
                      "pdf_sha256", "page_count"}
    assert v["lint_failed"] == ["pages"] and v["page_count"] == 2
    assert SENT not in json.dumps(d)                                  # no summary in the list


def test_a_stale_heartbeat_means_the_service_is_down(ready):
    ready.db.set_cv_worker_heartbeat((datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat())
    d = ready.client.get("/v1/me/jobs/job-2/preparation", headers=hdr(ready)).json()
    assert d["service"] == "down"


def test_preparation_needs_read_me_and_hides_other_users_runs(ready):
    run = prep(ready).json()["run"]
    other = {"Authorization": f"Bearer {ready.make_token(['read:me'], user_id='user-b')}"}
    # user-b has no row in the seed; the token factory still scopes the storage by user id
    d = ready.client.get("/v1/me/jobs/job-2/preparation", headers=other)
    if d.status_code == 200:
        assert d.json()["run"] is None or d.json()["run"]["id"] != run["id"]
    assert ready.client.get("/v1/me/jobs/job-2/preparation").status_code == 401


# ── list and /me ────────────────────────────────────────────────────────────

def test_the_applications_list_carries_the_preparation_badge(ready):
    with ready.db._conn() as c:
        c.execute("UPDATE jobs SET title = '' WHERE id = 'job-2'")
    prep(ready)
    items = ready.client.get("/v1/me/applications", headers=hdr(ready)).json()["items"]
    by_job = {i["job_id"]: i for i in items}
    assert by_job["job-2"]["preparation"] == {"status": "needs_you", "step": None, "needs_you": True}
    assert by_job["job-1"]["preparation"] is None


def test_the_applications_list_is_sorted_needs_you_first(ready):
    run = prep(ready).json()["run"]                              # job-2: queued
    ready.db.save_application("job-1", "a", "c")
    first = ready.client.get("/v1/me/applications", headers=hdr(ready)).json()["items"]
    assert [i["job_id"] for i in first][0] == "job-2"             # Preparing before no run
    ready.db.transition_application_run(run["id"], "running")
    ready.db.open_application_gate(run["id"], "fix", ["company"])
    again = ready.client.get("/v1/me/applications", headers=hdr(ready)).json()["items"]
    assert again[0]["job_id"] == "job-2" and again[0]["preparation"]["needs_you"] is True


def test_me_carries_the_flag(api_env):
    h = {"Authorization": f"Bearer {api_env.make_token(['read:me'])}"}
    assert api_env.client.get("/v1/me", headers=h).json()["cv_prepare_enabled"] is False
    api_env.db.set_config("cv_prepare_enabled", "on")
    assert api_env.client.get("/v1/me", headers=h).json()["cv_prepare_enabled"] is True
