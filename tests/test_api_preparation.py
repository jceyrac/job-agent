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
    p = by_job["job-2"]["preparation"]
    assert (p["status"], p["step"], p["needs_you"], p["missing"]) == ("needs_you", None, True, 1)
    assert p["updated_at"]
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


# ── decisions: fix, stop, retry (T038) ──────────────────────────────────────

def decide(api_env, body, job="job-2", scopes=("read:me", "write:me", "tasks:run")):
    return api_env.client.post(f"/v1/me/jobs/{job}/preparation/decision", json=body, headers=hdr(api_env, scopes))


def retry(api_env, job="job-2"):
    return api_env.client.post(f"/v1/me/jobs/{job}/preparation/retry", headers=hdr(api_env))


def blank(api_env, field):
    with api_env.db._conn() as c:
        c.execute(f"UPDATE jobs SET {field} = '' WHERE id = 'job-2'")


def test_fix_resumes_a_never_started_run_as_a_fresh_prepare(ready):
    blank(ready, "company")
    run = prep(ready).json()["run"]
    r = decide(ready, {"gate_seq": 1, "kind": "fix", "company": "Beta AG"})
    assert r.status_code == 200 and r.json()["run"]["status"] == "queued" and r.json()["run"]["gate"] is None
    t = ready.db.list_tasks(type="cv_prepare")[0]
    assert len(t) == 1 and t[0]["params"] == {"run_id": run["id"]}
    assert ready.db.get_application_run(run["id"])["decision"] == {"kind": "fix", "company": "Beta AG"}


def test_fix_on_a_started_run_enqueues_cv_resume_and_maps_the_contact_choice(ready):
    run = prep(ready).json()["run"]
    ready.db.transition_application_run(run["id"], "running", step="analysing")
    ready.db.open_application_gate(run["id"], "fix", ["contact_profile"])
    r = decide(ready, {"gate_seq": 1, "kind": "fix", "contact_profile": "swiss"})
    assert r.status_code == 200
    assert len(ready.db.list_tasks(type="cv_resume")[0]) == 1
    assert ready.db.get_application_run(run["id"])["decision"] == {"kind": "fix", "proposed_profile": "swiss"}


def test_fix_lists_the_missing_fields_in_a_422(ready):
    blank(ready, "company")
    prep(ready)
    r = decide(ready, {"gate_seq": 1, "kind": "fix", "title": "  "})
    assert r.status_code == 422 and r.json()["fields"] == ["company"]
    assert ready.db.get_active_application_run("job-2")["status"] == "needs_you"      # nothing consumed


def test_fix_rejects_a_bad_contact_profile_and_unknown_kinds(ready):
    prep(ready)
    assert decide(ready, {"gate_seq": 1, "kind": "fix", "contact_profile": "german"}).status_code == 422
    assert decide(ready, {"gate_seq": 1, "kind": "burn"}).status_code == 422


def test_a_stale_gate_seq_is_409_already_decided_with_the_current_run(ready):
    blank(ready, "company")
    run = prep(ready).json()["run"]
    r = decide(ready, {"gate_seq": 9, "kind": "fix", "company": "Beta AG"})
    assert r.status_code == 409 and r.json()["error"] == "already_decided"
    assert r.json()["run"]["id"] == run["id"] and r.json()["run"]["status"] == "needs_you"


def test_the_second_device_sees_already_decided(ready):
    blank(ready, "company")
    prep(ready)
    assert decide(ready, {"gate_seq": 1, "kind": "fix", "company": "Beta AG"}).status_code == 200
    again = decide(ready, {"gate_seq": 1, "kind": "fix", "company": "Other"})
    assert again.status_code == 409 and again.json()["run"]["status"] == "queued"
    assert len(ready.db.list_tasks(type="cv_prepare")[0]) == 1                          # no second task


def test_no_run_is_404(ready):
    assert decide(ready, {"gate_seq": 1, "kind": "stop"}).status_code == 404
    assert retry(ready).status_code == 404


def test_stop_at_a_gate_stops_the_run_and_leaves_the_job_alone(ready):
    blank(ready, "company")
    run = prep(ready).json()["run"]
    before = ready.db.get_job_for_prepare("job-2")["status"]
    r = decide(ready, {"gate_seq": 1, "kind": "stop"})
    assert r.status_code == 200 and r.json()["run"]["status"] == "stopped"
    assert ready.db.get_job_for_prepare("job-2")["status"] == before == "queued"      # not archived
    assert ready.db.get_active_application_run("job-2") is None


def test_stop_cancels_a_queued_task(ready):
    run = prep(ready).json()["run"]
    r = decide(ready, {"gate_seq": 0, "kind": "stop"})
    assert r.status_code == 200 and r.json()["run"]["status"] == "stopped"
    assert ready.db.list_tasks(type="cv_prepare")[0][0]["status"] == "cancelled"


def test_stop_asks_a_running_task_to_cancel(ready):
    run = prep(ready).json()["run"]
    task = ready.db.claim_next_task(("cv_prepare",))
    ready.db.transition_application_run(run["id"], "running", task_id=task["id"])
    r = decide(ready, {"gate_seq": 0, "kind": "stop"})
    assert r.status_code == 200 and r.json()["run"]["status"] == "stopped"
    assert ready.db.is_cancel_requested(task["id"]) is True


def test_stop_on_a_finished_run_is_409(ready):
    run = prep(ready).json()["run"]
    ready.db.transition_application_run(run["id"], "running")
    ready.db.open_application_gate(run["id"], "approval", [])
    ready.db.transition_application_run(run["id"], "stopped")
    assert decide(ready, {"gate_seq": 0, "kind": "stop"}).status_code == 409


def test_retry_continues_a_failed_run(ready):
    run = prep(ready).json()["run"]
    ready.db.transition_application_run(run["id"], "running", step="rendering")
    ready.db.transition_application_run(run["id"], "failed", error="boom")
    r = retry(ready)
    assert r.status_code == 200 and r.json()["run"]["status"] == "queued" and r.json()["run"]["error"] is None
    assert len(ready.db.list_tasks(type="cv_resume")[0]) == 1


def test_retry_of_a_run_that_never_started_is_a_fresh_prepare(ready):
    run = prep(ready).json()["run"]
    task = ready.db.claim_next_task(("cv_prepare",))
    ready.db.finish_task(task["id"], "failed", error="Import or fix your master CV")
    ready.db.transition_application_run(run["id"], "failed", error="Import or fix your master CV")
    assert retry(ready).status_code == 200
    assert len(ready.db.list_tasks(type="cv_prepare")[0]) == 2


def test_retry_is_409_unless_the_run_failed(ready):
    prep(ready)
    r = retry(ready)
    assert r.status_code == 409 and r.json()["error"] == "not_failed"


def test_decisions_need_both_scopes_and_never_echo_text(ready):
    blank(ready, "company")
    prep(ready)
    assert decide(ready, {"gate_seq": 1, "kind": "stop"}, scopes=("read:me", "write:me")).status_code == 403
    r = decide(ready, {"gate_seq": 7, "kind": "fix", "company": SENT})
    assert r.status_code == 409 and SENT not in r.text


# ── review: versions, files, pages, approve, revise (T045) ──────────────────

PNG = b"\x89PNG\r\n\x1a\n" + b"page"
PDF = b"%PDF-1.4 synthetic"


@pytest.fixture
def reviewed(ready, tmp_path, monkeypatch):
    """A run waiting for approval with one stored version (files on a temp data root)."""
    from api.routers import preparation
    monkeypatch.setattr(preparation, "data_root", lambda: str(tmp_path))
    run = prep(ready).json()["run"]
    ready.db.transition_application_run(run["id"], "running", step="rendering")
    rel = "cv_versions/user-a/job-2/v1"
    d = tmp_path / rel
    (d / "pages").mkdir(parents=True)
    (d / "Alex_Example_CV_Beta.pdf").write_bytes(PDF)
    (d / "Alex_Example_CV_Beta.docx").write_bytes(b"PK-docx")
    for i in (1, 2):
        (d / "pages" / f"p-{i}.png").write_bytes(PNG + bytes([i]))
    import hashlib
    ready.db.add_application_version(
        "job-2", run_id=run["id"], trigger="first", notes=None, master_version=1, identity_version=1,
        page_count=2, rel_dir=rel, pdf_sha256=hashlib.sha256(PDF).hexdigest(), docx_sha256="b" * 64,
        pdf_size=len(PDF), docx_size=7, lint_failed=["pages"], critique_unresolved=False,
        summary={"master_version": 1, "written": {"title": "T", "profile": "P"}})
    ready.db.open_application_gate(run["id"], "approval", [])
    ready.run_id = run["id"]
    return ready


def get(api_env, path, **kw):
    return api_env.client.get(f"/v1/me/jobs/job-2{path}", headers=hdr(api_env), **kw)


def test_version_detail_has_the_summary_and_flags(reviewed):
    r = get(reviewed, "/versions/1")
    assert r.status_code == 200
    d = r.json()
    assert d["summary"]["written"] == {"title": "T", "profile": "P"}
    assert d["lint_failed"] == ["pages"] and d["page_count"] == 2 and d["approved"] is False
    assert get(reviewed, "/versions/9").status_code == 404


def test_another_user_cannot_read_a_version(reviewed):
    other = {"Authorization": f"Bearer {reviewed.make_token(['read:me'], user_id='user-b')}"}
    for path in ("/versions/1", "/versions/1/pages/1", "/versions/1/file/pdf"):
        assert reviewed.client.get(f"/v1/me/jobs/job-2{path}", headers=other).status_code == 404


def test_a_page_is_a_private_png_and_bounds_are_checked(reviewed):
    r = get(reviewed, "/versions/1/pages/2")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.content == PNG + bytes([2]) and "no-store" in r.headers["cache-control"]
    assert get(reviewed, "/versions/1/pages/3").status_code == 404
    assert get(reviewed, "/versions/1/pages/0").status_code == 404
    assert get(reviewed, "/versions/1/pages/x").status_code == 422


def test_the_file_download_is_the_exact_stored_pdf(reviewed):
    import hashlib
    r = get(reviewed, "/versions/1/file/pdf")
    assert r.status_code == 200 and r.content == PDF
    assert r.headers["content-type"] == "application/pdf"
    assert "Alex_Example_CV_Beta.pdf" in r.headers["content-disposition"]
    assert r.headers["etag"] == f'"{hashlib.sha256(PDF).hexdigest()}"'
    assert "no-store" in r.headers["cache-control"]
    w = get(reviewed, "/versions/1/file/docx")
    assert w.status_code == 200 and w.content == b"PK-docx"
    assert get(reviewed, "/versions/1/file/exe").status_code == 422


def test_a_missing_file_is_404_and_no_path_comes_from_the_request(reviewed, tmp_path):
    (tmp_path / "cv_versions/user-a/job-2/v1/Alex_Example_CV_Beta.pdf").unlink()
    assert get(reviewed, "/versions/1/file/pdf").status_code == 404
    assert get(reviewed, "/versions/1/pages/..%2f..%2fx").status_code in (404, 422)


def test_approve_enqueues_a_resume_with_the_chosen_version(reviewed):
    r = decide(reviewed, {"gate_seq": 1, "kind": "approve", "version": 1})
    assert r.status_code == 200 and r.json()["run"]["status"] == "queued"
    assert reviewed.db.get_application_run(reviewed.run_id)["decision"] == {"kind": "approve", "version": 1}
    assert len(reviewed.db.list_tasks(type="cv_resume")[0]) == 1
    assert reviewed.db.get_application_version("job-2", 1)["approved"] == 0        # only after file_and_record


def test_approve_must_name_the_latest_version(reviewed):
    r = decide(reviewed, {"gate_seq": 1, "kind": "approve", "version": 7})
    assert r.status_code == 409 and r.json()["error"] == "not_latest"
    assert decide(reviewed, {"gate_seq": 1, "kind": "approve"}).status_code == 422


def test_approving_with_a_failed_check_is_still_possible(reviewed):
    assert reviewed.db.get_application_version("job-2", 1)["lint_failed"] == ["pages"]
    assert decide(reviewed, {"gate_seq": 1, "kind": "approve", "version": 1}).status_code == 200


def test_revise_needs_notes_and_enqueues_a_resume(reviewed):
    assert decide(reviewed, {"gate_seq": 1, "kind": "revise", "notes": "  "}).status_code == 422
    assert decide(reviewed, {"gate_seq": 1, "kind": "revise", "notes": "x" * 4001}).status_code == 422
    r = decide(reviewed, {"gate_seq": 1, "kind": "revise", "notes": "Shorten the profile.\nMove Powens up."})
    assert r.status_code == 200 and SENT not in r.text
    assert reviewed.db.get_application_run(reviewed.run_id)["decision"] == {
        "kind": "revise", "notes": "Shorten the profile.\nMove Powens up."}


def test_the_second_device_sees_already_decided_on_approval(reviewed):
    assert decide(reviewed, {"gate_seq": 1, "kind": "approve", "version": 1}).status_code == 200
    again = decide(reviewed, {"gate_seq": 1, "kind": "revise", "notes": "late"})
    assert again.status_code == 409 and again.json()["error"] == "already_decided"


def test_a_fix_answer_to_an_approval_gate_is_already_decided(reviewed):
    assert decide(reviewed, {"gate_seq": 1, "kind": "fix", "company": "X"}).status_code == 409


# ── findings: "Keep it" is stored on the version (spec 054 addition) ────────

def with_findings(api_env, ids=("unsupported_terms:zeppelin", "em_dash:x")):
    v = api_env.db.get_application_version("job-2", 1)
    s = dict(v["summary"], findings=[{"id": i, "check": i.split(":")[0]} for i in ids], acknowledged=[])
    with api_env.db._conn() as conn:
        conn.execute("UPDATE application_versions SET summary = ? WHERE user_id = 'user-a' AND job_id = 'job-2' AND version = 1",
                     (json.dumps(s),))


def keep(api_env, finding_id, n=1):
    return api_env.client.post(f"/v1/me/jobs/job-2/versions/{n}/findings/keep", headers=hdr(api_env),
                               json={"finding_id": finding_id})


def test_keeping_a_finding_clears_it_on_that_version_and_is_idempotent(reviewed):
    with_findings(reviewed)
    r = keep(reviewed, "unsupported_terms:zeppelin")
    assert r.status_code == 200 and r.json()["summary"]["acknowledged"] == ["unsupported_terms:zeppelin"]
    again = keep(reviewed, "unsupported_terms:zeppelin")
    assert again.status_code == 200 and again.json()["summary"]["acknowledged"] == ["unsupported_terms:zeppelin"]
    assert get(reviewed, "/versions/1").json()["summary"]["acknowledged"] == ["unsupported_terms:zeppelin"]


def test_keeping_an_unknown_finding_or_version_is_404_and_changes_nothing(reviewed):
    with_findings(reviewed)
    assert keep(reviewed, "nope").status_code == 404
    assert keep(reviewed, "em_dash:x", n=9).status_code == 404
    assert get(reviewed, "/versions/1").json()["summary"]["acknowledged"] == []


def test_keeping_needs_write_scope_and_another_user_cannot(reviewed):
    with_findings(reviewed)
    ro = {"Authorization": f"Bearer {reviewed.make_token(['read:me'])}"}
    assert reviewed.client.post("/v1/me/jobs/job-2/versions/1/findings/keep", headers=ro,
                                json={"finding_id": "em_dash:x"}).status_code == 403
    other = {"Authorization": f"Bearer {reviewed.make_token(['read:me', 'write:me'], user_id='user-b')}"}
    assert reviewed.client.post("/v1/me/jobs/job-2/versions/1/findings/keep", headers=other,
                                json={"finding_id": "em_dash:x"}).status_code == 404


def test_keeping_a_finding_never_blocks_or_changes_approval(reviewed):
    with_findings(reviewed)
    keep(reviewed, "em_dash:x")
    assert decide(reviewed, {"gate_seq": 1, "kind": "approve", "version": 1}).status_code == 200
