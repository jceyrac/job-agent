"""Spec 058 — editable timeline (interview details, `checked`), tracking read,
batch status update and its exact Undo, the `checked` leak test, and the API.
Synthetic data only; no network."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.storage import JobStorage

PAST = "2026-10-01"


@pytest.fixture
def db(tmp_path):
    return JobStorage(str(tmp_path / "t.db"))


def _add_job(path, job_id, company="Acme", company_id=None):
    conn = sqlite3.connect(path)
    if company_id is None:
        cur = conn.execute("SELECT id FROM companies WHERE name = ?", (company,)).fetchone()
        if cur is None:
            cur = (conn.execute(
                "INSERT INTO companies (name, name_normalized, status, first_seen_at, last_seen_at, created_at) "
                "VALUES (?, ?, 'prospect', '2026-01-01', '2026-01-01', '2026-01-01')",
                (company, company.lower())).lastrowid,)
        company_id = cur[0]
    conn.execute(
        "INSERT INTO jobs (id, title, company, company_id, source, first_seen, last_seen) "
        "VALUES (?, ?, ?, ?, 'test', '2026-01-01', '2026-01-01')",
        (job_id, f"PM {job_id}", company, company_id))
    conn.commit()
    conn.close()


def _applied(db, job_id, when="2026-10-01"):
    _add_job(db.db_path, job_id)
    db.record_lifecycle_event(job_id, event="application_submitted", occurred_at=when, new_status="applied")


def _snapshot(db, job_ids):
    """Everything an undo must restore, without autoincrement ids."""
    with db._conn() as conn:
        marks = ",".join("?" for _ in job_ids)
        t = [tuple(r) for r in conn.execute(
            f"SELECT job_id, status, notes, changed_at FROM job_tracking WHERE user_id = ? AND job_id IN ({marks}) ORDER BY job_id",
            (db.user_id, *job_ids))]
        h = [tuple(r) for r in conn.execute(
            f"SELECT job_id, status, changed_at FROM status_history WHERE user_id = ? AND job_id IN ({marks}) ORDER BY job_id, id",
            (db.user_id, *job_ids))]
        i = [tuple(r) for r in conn.execute(
            f"SELECT job_id, type, outcome, occurred_at, notes, interview_type, interview_round FROM interactions "
            f"WHERE user_id = ? AND job_id IN ({marks}) ORDER BY job_id, id", (db.user_id, *job_ids))]
    return t, h, i


# ── T003/T004: columns, interview details, checked mark ─────────────────────

def test_columns_exist_and_the_migration_is_idempotent(tmp_path):
    path = str(tmp_path / "old.db")
    JobStorage(path)
    conn = sqlite3.connect(path)
    conn.execute("ALTER TABLE interactions DROP COLUMN interview_type")
    conn.execute("ALTER TABLE interactions DROP COLUMN interview_round")
    conn.commit()
    conn.close()
    JobStorage(path)                       # an old DB gets the columns back
    JobStorage(path)                       # and a second init changes nothing
    conn = sqlite3.connect(path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(interactions)")}
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert {"interview_type", "interview_round"} <= cols
    assert {"status_batches", "status_batch_items"} <= tables


def test_interview_details_are_stored_and_old_rows_read_back_empty(db):
    _applied(db, "j1")
    db.record_lifecycle_event("j1", event="interview", occurred_at="2026-10-10", new_status="interviewing",
                              interview_type="video", interview_round=2)
    ev = {e["type"]: e for e in db.get_lifecycle_events("j1")}
    assert ev["interview"]["interview_type"] == "video" and ev["interview"]["interview_round"] == 2
    assert ev["application_submitted"]["interview_type"] is None and ev["application_submitted"]["interview_round"] is None


@pytest.mark.parametrize("event,kw", [
    ("interview_invited", {"interview_type": "phone"}),
    ("interview", {"interview_type": "zoom"}),
    ("interview", {"interview_round": 0}),
    ("interview", {"interview_round": "2"}),
])
def test_interview_details_refused_on_other_events_and_bad_values(db, event, kw):
    _applied(db, "j1")
    with pytest.raises(ValueError):
        db.record_lifecycle_event("j1", event=event, occurred_at="2026-10-10", new_status="interviewing", **kw)
    assert [e["type"] for e in db.get_lifecycle_events("j1")] == ["application_submitted"]


def test_update_lifecycle_event_changes_type_and_round_of_an_interview_only(db):
    _applied(db, "j1")
    db.record_lifecycle_event("j1", event="interview", occurred_at="2026-10-10", new_status="interviewing",
                              interview_type="phone", interview_round=1)
    ev = {e["type"]: e["id"] for e in db.get_lifecycle_events("j1")}
    db.update_lifecycle_event(ev["interview"], interview_type="onsite", interview_round=3)
    got = [e for e in db.get_lifecycle_events("j1") if e["type"] == "interview"][0]
    assert (got["interview_type"], got["interview_round"]) == ("onsite", 3)
    with pytest.raises(ValueError):
        db.update_lifecycle_event(ev["application_submitted"], interview_round=1)


def test_checked_mark_changes_nothing_but_the_timeline(db):
    _applied(db, "j1")
    before = _snapshot(db, ["j1"])
    db.record_checked_mark("j1", occurred_at="2026-11-01", notes="still open")
    t, h, i = _snapshot(db, ["j1"])
    assert (t, h) == (before[0], before[1])                          # no status, history or tracking change
    assert len(i) == len(before[2]) + 1 and i[-1][1] == "checked"
    assert [e["type"] for e in db.get_lifecycle_events("j1")] == ["application_submitted"]   # hidden by default
    assert db.get_lifecycle_events("j1", include_checked=True)[-1]["type"] == "checked"
    summary = db.get_lifecycle_summary("j1")
    assert summary["stage"] == "Applied" and summary["last_event_date"] == "2026-10-01"
    assert db.reconcile_lifecycle_status("j1") == "applied"


def test_checked_mark_date_rules_and_untracked_job(db):
    _applied(db, "j1")
    with pytest.raises(ValueError):
        db.record_checked_mark("j1", occurred_at="2999-01-01")
    with pytest.raises(ValueError):
        db.record_checked_mark("j1", occurred_at="2026-09-01")      # before the application date
    _add_job(db.db_path, "j2")
    with pytest.raises(ValueError):
        db.record_checked_mark("j2", occurred_at=PAST)               # no tracking row: not an application


def test_deleting_the_event_that_set_the_status_recomputes_it(db):
    _applied(db, "j1")
    db.record_lifecycle_event("j1", event="interview", occurred_at="2026-10-10", new_status="interviewing")
    iid = [e["id"] for e in db.get_lifecycle_events("j1") if e["type"] == "interview"][0]
    db.delete_lifecycle_event(iid)
    assert db.reconcile_lifecycle_status("j1") == "applied"
    assert db.get_tracking_status("j1") == "applied"


# ── T009/T010: tracking read ────────────────────────────────────────────────

def test_tracked_applications_dates_filters_and_sort(db):
    _applied(db, "a", "2026-10-05")
    _applied(db, "b", "2026-11-12")
    _applied(db, "c", "2026-11-20")
    db.record_lifecycle_event("c", event="interview", occurred_at="2026-11-26", new_status="interviewing",
                              interview_type="video", interview_round=1)
    db.record_checked_mark("a", occurred_at="2026-12-01")
    _add_job(db.db_path, "d")
    db.set_status("d", "applied")                                    # applied with no submitted event
    _add_job(db.db_path, "e")
    db.record_lifecycle_event("e", event="application_submitted", occurred_at="2026-10-02", new_status="applied")
    db.record_lifecycle_event("e", event="decision_received", occurred_at="2026-10-20", new_status="rejected", outcome="negative")

    rows = {r["job_id"]: r for r in db.get_tracked_applications()}
    assert set(rows) == {"a", "b", "c", "d"}                         # default statuses; e is closed
    assert rows["a"]["applied_at"] == "2026-10-05" and rows["a"]["last_news_at"] == "2026-12-01"   # checked counts
    assert rows["c"]["interview_round"] == 1 and rows["c"]["last_news_at"] == "2026-11-26"
    assert rows["d"]["applied_at"] is not None                       # from the first `applied` history row
    assert {r["job_id"] for r in db.get_tracked_applications(statuses=["rejected"])} == {"e"}
    assert {r["job_id"] for r in db.get_tracked_applications(applied_from="2026-11-01", applied_to="2026-11-30")} == {"b", "c"}
    assert {r["job_id"] for r in db.get_tracked_applications(last_news_before="2026-11-20")} == {"b"}
    order = [r["job_id"] for r in db.get_tracked_applications(sort="last_news")]
    assert order.index("b") < order.index("c") < order.index("a")    # oldest news first


# ── T011/T012: batch ────────────────────────────────────────────────────────

MAPPING = [
    ("interviewing", "interviewing", "interview_invited", None, None),
    ("offer", "offer", "decision_received", "positive", None),
    ("rejected", "rejected", "decision_received", "negative", "too senior"),
    ("no_reply", "rejected", "decision_received", "negative", "No reply"),
    ("withdrawn", "withdrawn", "withdrawn", None, "found another"),
]


@pytest.mark.parametrize("outcome,status,event,decision,notes", MAPPING)
def test_batch_outcome_mapping(db, outcome, status, event, decision, notes):
    _applied(db, "j1")
    given = notes if outcome in ("rejected", "withdrawn") else None
    res = db.apply_status_batch(outcome, "2026-11-30", [{"job_id": "j1"}], notes=given)
    assert (res["updated"], res["skipped"]) == (1, 0)
    assert db.get_tracking_status("j1") == status
    last = db.get_lifecycle_events("j1")[-1]
    assert (last["type"], last["outcome"], last["occurred_at"]) == (event, decision, "2026-11-30")
    assert (last["notes"] or None) == notes


def test_no_reply_keeps_extra_notes(db):
    _applied(db, "j1")
    db.apply_status_batch("no_reply", "2026-11-30", [{"job_id": "j1"}], notes="chased twice")
    assert db.get_lifecycle_events("j1")[-1]["notes"] == "No reply: chased twice"


def test_no_change_records_a_checked_mark_only(db):
    _applied(db, "j1")
    before = _snapshot(db, ["j1"])
    res = db.apply_status_batch("no_change", "2026-11-30", [{"job_id": "j1"}])
    assert res["results"][0]["new_status"] == "applied"
    assert _snapshot(db, ["j1"])[:2] == before[:2]
    assert db.get_lifecycle_events("j1", include_checked=True)[-1]["type"] == "checked"


def test_per_row_date_override_and_default(db):
    _applied(db, "j1")
    _applied(db, "j2")
    db.apply_status_batch("no_reply", "2026-11-30", [{"job_id": "j1", "occurred_at": "2026-11-15"}, {"job_id": "j2"}])
    assert db.get_lifecycle_events("j1")[-1]["occurred_at"] == "2026-11-15"
    assert db.get_lifecycle_events("j2")[-1]["occurred_at"] == "2026-11-30"


def test_batch_skips_with_plain_reasons_and_never_blocks_the_others(db):
    _applied(db, "ok")
    _applied(db, "closed")
    db.record_lifecycle_event("closed", event="decision_received", occurred_at="2026-10-20",
                              new_status="rejected", outcome="negative")
    _add_job(db.db_path, "fresh")
    _applied(db, "early", "2026-11-20")
    res = db.apply_status_batch("interviewing", "2026-11-10", [
        {"job_id": "ok"}, {"job_id": "closed"}, {"job_id": "fresh"}, {"job_id": "early"},
        {"job_id": "ghost"}, {"job_id": "ok", "occurred_at": "2999-01-01"}])
    got = {r["job_id"]: r for r in res["results"]}
    assert got["ok"]["result"] == "updated"                           # first occurrence wins, duplicate ignored
    assert got["closed"]["reason"] == "already rejected"
    assert got["fresh"]["reason"] == "not applied yet"
    assert got["early"]["reason"] == "date before the application date"
    assert got["ghost"]["reason"] == "job not found"
    assert (res["updated"], res["skipped"]) == (1, 4)
    assert db.get_tracking_status("closed") == "rejected" and db.get_tracking_status("early") == "applied"
    future = db.apply_status_batch("interviewing", "2026-11-30", [{"job_id": "fresh"}, {"job_id": "ok", "occurred_at": "2999-01-01"}])
    assert {r["job_id"]: r["reason"] for r in future["results"]}["ok"] == "date is in the future"


@pytest.mark.parametrize("kwargs", [
    {"outcome": "bogus", "occurred_at": "2026-11-30", "items": [{"job_id": "j1"}]},
    {"outcome": "offer", "occurred_at": "", "items": [{"job_id": "j1"}]},
    {"outcome": "offer", "occurred_at": "30 Nov", "items": [{"job_id": "j1"}]},
    {"outcome": "offer", "occurred_at": "2026-11-30", "items": []},
    {"outcome": "offer", "occurred_at": "2026-11-30", "items": [{"job_id": f"j{n}"} for n in range(101)]},
    {"outcome": "offer", "occurred_at": "2026-11-30", "items": [{"job_id": "j1", "occurred_at": "soon"}]},
])
def test_invalid_batches_write_nothing(db, kwargs):
    _applied(db, "j1")
    before = _snapshot(db, ["j1"])
    with pytest.raises(ValueError):
        db.apply_status_batch(**kwargs)
    assert _snapshot(db, ["j1"]) == before
    with db._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM status_batches").fetchone()[0] == 0


def test_a_failure_after_the_event_write_leaves_no_change_event_or_item(db, monkeypatch):
    """CTO C2: the undo record commits with the change, or neither does."""
    _applied(db, "j1")
    before = _snapshot(db, ["j1"])
    with db._conn() as conn:
        conn.execute("INSERT INTO status_batches (id, user_id, outcome, occurred_at, created_at) VALUES ('b1', ?, 'offer', '2026-11-30', '2026-12-01')", (db.user_id,))

    def boom(*a, **k):
        raise RuntimeError("disk full")
    monkeypatch.setattr(db, "_record_batch_item", boom)
    with pytest.raises(RuntimeError):
        db.record_lifecycle_event("j1", event="decision_received", occurred_at="2026-11-30",
                                  new_status="offer", outcome="positive", batch_id="b1")
    assert _snapshot(db, ["j1"]) == before
    with db._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM status_batch_items").fetchone()[0] == 0


# ── Undo ────────────────────────────────────────────────────────────────────

def test_undo_of_a_20_job_mixed_batch_restores_every_job_exactly(db):
    ids = [f"j{n:02d}" for n in range(20)]
    for n, j in enumerate(ids):
        _applied(db, j, f"2026-10-{(n % 20) + 1:02d}")
    db.record_lifecycle_event("j01", event="interview", occurred_at="2026-10-25", new_status="interviewing")
    db.set_note("j02", "keep this note")
    before = _snapshot(db, ids)
    res = db.apply_status_batch("no_reply", "2026-11-30", [{"job_id": j, "occurred_at": "2026-11-15" if n % 4 == 0 else None}
                                                          for n, j in enumerate(ids)])
    assert res["updated"] == 20
    assert _snapshot(db, ids) != before
    out = db.undo_status_batch(res["batch_id"])
    assert out["restored"] == 20 and out["skipped"] == []
    assert _snapshot(db, ids) == before


def test_undo_handles_status_unchanged_items(db):
    _applied(db, "j1")
    db.record_lifecycle_event("j1", event="interview_invited", occurred_at="2026-10-05", new_status="interviewing")
    _applied(db, "j2")
    before = _snapshot(db, ["j1", "j2"])
    res = db.apply_status_batch("interviewing", "2026-10-20", [{"job_id": "j1"}, {"job_id": "j2"}])
    mark = db.apply_status_batch("no_change", "2026-10-21", [{"job_id": "j2"}])      # newest batch
    db.undo_status_batch(mark["batch_id"])
    db.undo_status_batch(res["batch_id"])
    assert _snapshot(db, ["j1", "j2"]) == before


def test_undo_skips_a_job_changed_elsewhere_and_restores_the_rest(db):
    _applied(db, "j1")
    _applied(db, "j2")
    res = db.apply_status_batch("rejected", "2026-11-30", [{"job_id": "j1"}, {"job_id": "j2"}])
    db.set_status("j1", "archived", notes="manual")                  # changed after the batch
    out = db.undo_status_batch(res["batch_id"])
    assert out["restored"] == 1 and out["skipped"] == [{"job_id": "j1", "reason": "changed since"}]
    assert db.get_tracking_status("j1") == "archived" and db.get_tracking_status("j2") == "applied"


def test_undo_only_the_newest_batch_once_and_inside_the_window(db):
    _applied(db, "j1")
    _applied(db, "j2")
    first = db.apply_status_batch("no_change", "2026-11-01", [{"job_id": "j1"}])
    second = db.apply_status_batch("no_change", "2026-11-02", [{"job_id": "j2"}])
    with pytest.raises(ValueError):
        db.undo_status_batch(first["batch_id"])                      # not the newest
    db.undo_status_batch(second["batch_id"])
    with pytest.raises(ValueError):
        db.undo_status_batch(second["batch_id"])                     # already undone
    old = (datetime.now(timezone.utc) - timedelta(minutes=61)).isoformat()
    with db._conn() as conn:
        conn.execute("UPDATE status_batches SET created_at = ? WHERE id = ?", (old, first["batch_id"]))
    with pytest.raises(ValueError):
        db.undo_status_batch(first["batch_id"])                      # window passed
    with pytest.raises(LookupError):
        db.undo_status_batch("nope")


# ── C4 / E3: `checked` stays invisible outside the timeline and the tracking read ──

def test_checked_marks_do_not_leak_into_any_interactions_reader(db):
    _applied(db, "j1")
    cid = db.get_company_by_id(1)["id"] if db.get_company_by_id(1) else 1
    snap = lambda: {
        "interactions": [i["type"] for i in db.get_company_interactions(cid)],
        "summary": db.get_company_relationship_summary(cid),
        "by_id": {k: v for k, v in (db.get_company_by_id(cid) or {}).items() if k in ("interaction_count", "last_interaction_at")},
        "stats": db.get_database_stats()["total_interactions"],
        "lifecycle": db.get_lifecycle_summary("j1"),
        "events": [e["type"] for e in db.get_lifecycle_events("j1")],
        "activity": len(db.build_activity_rows("2020-01-01", "2030-01-01")),
        "companies": [(c["interaction_count"], c["last_interaction_at"]) for c in db.get_companies()],
    }
    before = snap()
    db.record_checked_mark("j1", occurred_at="2026-12-01")
    assert snap() == before
    # NULL interview details are tolerated by every reader above (existing rows have them)
    assert db.get_lifecycle_events("j1", include_checked=True)[-1]["interview_type"] is None


# ── API (T007/T009/T013) ────────────────────────────────────────────────────

def _auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api(api_env):
    """api_env plus three fresh applied jobs for user-a."""
    for j in ("p1", "p2", "p3"):
        _add_job(api_env.path, j, company_id=1)
        api_env.db.record_lifecycle_event(j, event="application_submitted", occurred_at="2026-10-01", new_status="applied")
    api_env.tok = api_env.make_token(["read:me", "write:me"])
    api_env.h = _auth(api_env.tok)
    return api_env


def test_api_interview_event_with_type_and_round(api):
    body = {"event": "interview", "occurred_at": "2026-10-10", "new_status": "interviewing",
            "interview_type": "video", "interview_round": 1}
    r = api.client.post("/v1/me/jobs/p1/events", json=body, headers=api.h)
    assert r.status_code == 200
    iv = [e for e in r.json() if e["type"] == "interview"][0]
    assert (iv["interview_type"], iv["interview_round"]) == ("video", 1)
    d = api.client.get("/v1/me/jobs/p1", headers=api.h).json()
    assert [e["interview_type"] for e in d["events"] if e["type"] == "interview"] == ["video"]
    ev = iv["id"]
    r = api.client.patch(f"/v1/me/jobs/p1/events/{ev}", json={"interview_type": "onsite"}, headers=api.h)
    assert r.status_code == 200 and [e for e in r.json() if e["id"] == ev][0]["interview_type"] == "onsite"


@pytest.mark.parametrize("extra", [
    {"event": "interview_invited", "interview_type": "phone"},
    {"event": "interview", "interview_type": "zoom"},
    {"event": "interview", "interview_round": 0},
])
def test_api_interview_details_validation(api, extra):
    body = {"occurred_at": "2026-10-10", "new_status": "interviewing", **extra}
    assert api.client.post("/v1/me/jobs/p1/events", json=body, headers=api.h).status_code == 422
    assert api.db.get_tracking_status("p1") == "applied"


def test_api_checked_event(api):
    ok = api.client.post("/v1/me/jobs/p1/events", headers=api.h,
                         json={"event": "checked", "occurred_at": "2026-11-05", "new_status": "applied", "notes": "still open"})
    assert ok.status_code == 200 and ok.json()[-1]["type"] == "checked" and api.db.get_tracking_status("p1") == "applied"
    bad = api.client.post("/v1/me/jobs/p1/events", headers=api.h,
                          json={"event": "checked", "occurred_at": "2026-11-05", "new_status": "interviewing"})
    assert bad.status_code == 422
    detail = api.client.get("/v1/me/jobs/p1", headers=api.h).json()
    assert detail["events"][-1]["type"] == "checked" and detail["lifecycle"]["stage"] == "Applied"


def test_api_delete_event_recomputes_status(api):
    api.client.post("/v1/me/jobs/p1/events", headers=api.h,
                    json={"event": "interview", "occurred_at": "2026-10-10", "new_status": "interviewing"})
    ev = [e for e in api.db.get_lifecycle_events("p1") if e["type"] == "interview"][0]["id"]
    assert api.client.delete(f"/v1/me/jobs/p1/events/{ev}", headers=api.h).status_code == 204
    assert api.db.get_tracking_status("p1") == "applied"


def test_api_tracking_endpoint(api):
    r = api.client.get("/v1/me/applications/tracking", headers=api.h)
    assert r.status_code == 200
    ids = {i["job_id"] for i in r.json()["items"]}
    assert {"p1", "p2", "p3"} <= ids and r.json()["total"] == len(ids)
    item = [i for i in r.json()["items"] if i["job_id"] == "p1"][0]
    assert item["applied_at"] == "2026-10-01" and item["last_news_at"] == "2026-10-01" and item["status"] == "applied"
    q = api.client.get("/v1/me/applications/tracking?applied_from=2026-10-01&applied_to=2026-10-31&last_news_before=2026-10-15&limit=1",
                       headers=api.h).json()
    assert q["limit"] == 1 and len(q["items"]) == 1 and q["total"] >= 3
    assert api.client.get("/v1/me/applications/tracking?applied_from=nope", headers=api.h).status_code == 422
    assert api.client.get("/v1/me/applications/tracking?sort=bogus", headers=api.h).status_code == 422
    assert api.client.get("/v1/me/applications/tracking", headers=_auth(api.make_token(["read:catalogue"]))).status_code == 403
    # the CV-based list is untouched
    assert api.client.get("/v1/me/applications", headers=api.h).status_code == 200


def test_api_batch_update_and_undo(api):
    body = {"outcome": "no_reply", "occurred_at": "2026-11-30",
            "items": [{"job_id": "p1"}, {"job_id": "p2", "occurred_at": "2026-11-15"}, {"job_id": "nope"}]}
    r = api.client.post("/v1/me/applications/batch-status", json=body, headers=api.h)
    assert r.status_code == 200
    out = r.json()
    assert (out["updated"], out["skipped"], out["outcome"]) == (2, 1, "no_reply")
    assert {x["job_id"]: x["result"] for x in out["results"]} == {"p1": "updated", "p2": "updated", "nope": "skipped"}
    assert out["undo_until"] > "2026-12-01"
    assert api.db.get_tracking_status("p1") == "rejected"
    undo = api.client.post(f"/v1/me/applications/batches/{out['batch_id']}/undo", headers=api.h)
    assert undo.status_code == 200 and undo.json()["restored"] == 2
    assert api.db.get_tracking_status("p1") == "applied" and api.db.get_tracking_status("p2") == "applied"
    again = api.client.post(f"/v1/me/applications/batches/{out['batch_id']}/undo", headers=api.h)
    assert again.status_code == 409
    assert api.client.post("/v1/me/applications/batches/unknown/undo", headers=api.h).status_code == 404


@pytest.mark.parametrize("body", [
    {"outcome": "no_reply", "items": [{"job_id": "p1"}]},                                   # date missing
    {"outcome": "no_reply", "occurred_at": "30 Nov", "items": [{"job_id": "p1"}]},         # bad date
    {"outcome": "bogus", "occurred_at": "2026-11-30", "items": [{"job_id": "p1"}]},
    {"outcome": "offer", "occurred_at": "2026-11-30", "items": []},
    {"outcome": "offer", "occurred_at": "2026-11-30", "items": [{"job_id": f"x{n}"} for n in range(101)]},
])
def test_api_batch_validation_writes_nothing(api, body):
    assert api.client.post("/v1/me/applications/batch-status", json=body, headers=api.h).status_code == 422
    assert api.db.get_tracking_status("p1") == "applied"


def test_api_batch_scopes(api):
    body = {"outcome": "offer", "occurred_at": "2026-11-30", "items": [{"job_id": "p1"}]}
    ro = _auth(api.make_token(["read:me"]))
    assert api.client.post("/v1/me/applications/batch-status", json=body, headers=ro).status_code == 403
    assert api.client.post("/v1/me/applications/batches/x/undo", headers=ro).status_code == 403
    assert api.client.post("/v1/me/applications/batch-status", json=body).status_code == 401
    assert api.db.get_tracking_status("p1") == "applied"


def test_api_batch_never_touches_another_users_job(api):
    other = api.make_token(["read:me", "write:me"], user_id="user-b")
    body = {"outcome": "offer", "occurred_at": "2026-11-30", "items": [{"job_id": "p1"}]}
    r = api.client.post("/v1/me/applications/batch-status", json=body, headers=_auth(other))
    assert r.status_code == 200 and r.json()["results"][0]["result"] == "skipped"
    assert api.db.get_tracking_status("p1") == "applied"


# ── PO staging feedback: reasons, "applied first" compound write, checked on open applications ──

def _ready(db, job_id):
    _add_job(db.db_path, job_id)
    db.set_status(job_id, "ready")


def _state(db, job_id):
    return _snapshot(db, [job_id])


def test_event_after_applied_first_records_both_in_one_write(db):
    _ready(db, "r1")
    db.record_lifecycle_event("r1", event="interview_invited", occurred_at="2026-11-20",
                              new_status="interviewing", applied_at="2026-11-12")
    types = [(e["type"], e["occurred_at"][:10]) for e in db.get_lifecycle_events("r1")]
    assert types == [("application_submitted", "2026-11-12"), ("interview_invited", "2026-11-20")]
    assert db.get_tracking_status("r1") == "interviewing"
    with db._conn() as c:
        hist = [r[0] for r in c.execute("select status from status_history where user_id=? and job_id='r1' order by id", (db.user_id,))]
    assert hist[-2:] == ["applied", "interviewing"]


@pytest.mark.parametrize("event,status,outcome", [
    ("interview", "interviewing", None),
    ("decision_received", "offer", "positive"),
    ("decision_received", "rejected", "negative"),
    ("withdrawn", "withdrawn", None),
])
def test_every_follow_up_event_works_from_a_job_not_yet_applied(db, event, status, outcome):
    _ready(db, "r1")
    db.record_lifecycle_event("r1", event=event, occurred_at="2026-11-20", new_status=status,
                              outcome=outcome, applied_at="2026-11-20")      # same day is allowed
    assert db.get_tracking_status("r1") == status
    assert [e["type"] for e in db.get_lifecycle_events("r1")][0] == "application_submitted"


def test_applied_date_after_the_event_date_refused_and_nothing_written(db):
    _ready(db, "r1")
    before = _state(db, "r1")
    with pytest.raises(ValueError):
        db.record_lifecycle_event("r1", event="interview_invited", occurred_at="2026-11-10",
                                  new_status="interviewing", applied_at="2026-11-12")
    assert _state(db, "r1") == before                                          # one transaction: neither row


def test_future_applied_date_refused_and_nothing_written(db):
    _ready(db, "r1")
    before = _state(db, "r1")
    with pytest.raises(ValueError):
        db.record_lifecycle_event("r1", event="interview_invited", occurred_at="2026-11-20",
                                  new_status="interviewing", applied_at="2999-01-01")
    assert _state(db, "r1") == before


def test_without_applied_date_a_not_applied_job_is_still_refused(db):
    _ready(db, "r1")
    with pytest.raises(ValueError, match="Disallowed transition"):
        db.record_lifecycle_event("r1", event="interview_invited", occurred_at="2026-11-20", new_status="interviewing")


def test_applied_date_is_ignored_when_the_job_is_already_applied(db):
    _applied(db, "a1", "2026-10-01")
    db.record_lifecycle_event("a1", event="interview_invited", occurred_at="2026-11-20",
                              new_status="interviewing", applied_at="2026-11-01")
    assert [e["type"] for e in db.get_lifecycle_events("a1")] == ["application_submitted", "interview_invited"]


def test_compound_write_failing_on_the_second_event_leaves_no_applied_row(db):
    _ready(db, "r1")
    before = _state(db, "r1")
    with pytest.raises(ValueError):
        db.record_lifecycle_event("r1", event="interview", occurred_at="2026-11-20", new_status="interviewing",
                                  interview_type="zoom", applied_at="2026-11-12")
    assert _state(db, "r1") == before


@pytest.mark.parametrize("msg,status,expect", [
    ("Disallowed transition: ready -> interviewing (event 'interview_invited')", "ready", "applied"),
    ("Disallowed transition: rejected -> interviewing (event 'x')", "rejected", "already rejected"),
    ("Disallowed transition: offer -> interviewing (event 'x')", "offer", "offer"),
    ("Disallowed transition: archived -> applied (event 'x')", "archived", "not an open application"),
    ("interview_invited date 2999-01-01 is in the future (today 2026-12-21)", "applied", "in the future"),
    ("Event interview date 2026-09-01 is before the application date 2026-10-01", "applied", "before the application date (2026-10-01)"),
    ("Interview date 2026-12-01 is after the terminal event date 2026-11-01", "rejected", "after the application was closed"),
])
def test_refusals_are_explained_in_plain_words(msg, status, expect):
    text = JobStorage.explain_lifecycle_error(msg, status)
    assert expect in text and "Check the date" not in text and "->" not in text


def test_unrelated_refusal_never_gets_a_date_message():
    assert "date" not in JobStorage.explain_lifecycle_error("Event 'x' implies status 'y', not 'z'", "applied").lower()
    assert "date" not in JobStorage.explain_lifecycle_error("something odd", "applied").lower()


def test_checked_mark_needs_an_open_application(db):
    _ready(db, "r1")
    with pytest.raises(ValueError, match="not an application"):
        db.record_checked_mark("r1", occurred_at=PAST)


def test_api_refusal_carries_the_reason(api):
    _add_job(api.path, "r9", company_id=1)
    api.db.set_status("r9", "ready")
    r = api.client.post("/v1/me/jobs/r9/events", headers=api.h,
                        json={"event": "interview_invited", "occurred_at": "2026-11-20", "new_status": "interviewing"})
    assert r.status_code == 422 and "applied" in r.json()["message"].lower() and "date" not in r.json()["message"].lower()
    ok = api.client.post("/v1/me/jobs/r9/events", headers=api.h,
                         json={"event": "interview_invited", "occurred_at": "2026-11-20", "new_status": "interviewing",
                               "applied_at": "2026-11-12"})
    assert ok.status_code == 200 and [e["type"] for e in ok.json()][:2] == ["application_submitted", "interview_invited"]
    assert api.db.get_tracking_status("r9") == "interviewing"
    future = api.client.post("/v1/me/jobs/p1/events", headers=api.h,
                             json={"event": "interview_invited", "occurred_at": "2999-01-01", "new_status": "interviewing"})
    assert future.status_code == 422 and "future" in future.json()["message"]
    early = api.client.post("/v1/me/jobs/p2/events", headers=api.h,
                            json={"event": "interview_invited", "occurred_at": "2026-09-01", "new_status": "interviewing"})
    assert early.status_code == 422 and "before the application date" in early.json()["message"]
