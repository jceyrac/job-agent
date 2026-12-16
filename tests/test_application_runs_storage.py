"""Application runs and versions storage (spec 054, T020): state machine, concurrency, isolation."""
import sqlite3
import threading

import pytest

from core import storage as st
from core.storage import JobStorage

LEGAL = {
    ("queued", "running"), ("queued", "failed"),
    ("running", "needs_you"), ("running", "awaiting_approval"), ("running", "ready"), ("running", "failed"),
    ("needs_you", "queued"), ("needs_you", "stopped"),
    ("awaiting_approval", "queued"), ("awaiting_approval", "stopped"),
    ("failed", "queued"), ("failed", "stopped"),
    ("queued", "stopped"), ("running", "stopped"),      # Stop while it waits or works (T039)
}
STATUSES = ("queued", "running", "needs_you", "awaiting_approval", "ready", "failed", "stopped")


@pytest.fixture
def path(tmp_path):
    p = str(tmp_path / "r.db")
    JobStorage(p)
    return p


@pytest.fixture
def db(path):
    return JobStorage(path, user_id="user-a")


def put_in(db, run_id, status):
    """Force a run into a status for a transition test (test-only, bypasses the machine)."""
    with db._conn() as conn:
        conn.execute("UPDATE application_runs SET status = ? WHERE id = ?", (status, run_id))


def version(db, run, trigger="first", **kw):
    args = dict(run_id=run["id"], trigger=trigger, notes=None, master_version=3, identity_version=2,
                page_count=2, rel_dir="cv_versions/user-a/job1/v1", pdf_sha256="a" * 64,
                docx_sha256="b" * 64, pdf_size=10, docx_size=20, lint_failed=[], critique_unresolved=False,
                summary={"roles": []})
    args.update(kw)
    return db.add_application_version(run["job_id"], **args)


# ── schema ─────────────────────────────────────────────────────────────────

def test_tables_and_column_are_created_and_added_to_old_databases(tmp_path):
    p = str(tmp_path / "old.db")
    JobStorage(p)
    conn = sqlite3.connect(p)
    conn.execute("DROP TABLE application_runs")
    conn.execute("DROP TABLE application_versions")
    conn.execute("ALTER TABLE job_applications DROP COLUMN approved_version")
    conn.commit()
    conn.close()
    JobStorage(p)
    conn = sqlite3.connect(p)
    assert {r[1] for r in conn.execute("PRAGMA table_info(job_applications)")} >= {"approved_version", "master_version"}
    runs = {r[1] for r in conn.execute("PRAGMA table_info(application_runs)")}
    vers = {r[1] for r in conn.execute("PRAGMA table_info(application_versions)")}
    conn.close()
    assert {"id", "user_id", "job_id", "thread_id", "status", "step", "directions", "gate_kind", "gate_seq",
            "gate_fields", "error", "task_id", "master_version", "created_at", "updated_at",
            "finished_at"} <= runs
    assert {"user_id", "job_id", "version", "run_id", "trigger", "notes", "master_version", "identity_version",
            "page_count", "rel_dir", "pdf_sha256", "docx_sha256", "pdf_size", "docx_size", "lint_failed",
            "critique_unresolved", "summary", "approved", "created_at"} <= vers


# ── state machine ──────────────────────────────────────────────────────────

def test_create_defaults(db):
    r = db.create_application_run("job1", directions="make it short")
    assert r["status"] == "queued" and r["thread_id"] == f"app-{r['id']}" and r["gate_seq"] == 0
    assert r["directions"] == "make it short" and r["gate_kind"] is None


def test_create_directly_in_needs_you_opens_gate_one(db):
    r = db.create_application_run("job1", status="needs_you", gate_fields=["title", "company"])
    assert r["status"] == "needs_you" and r["gate_kind"] == "fix" and r["gate_seq"] == 1
    assert r["gate_fields"] == ["title", "company"]


@pytest.mark.parametrize("frm", STATUSES)
@pytest.mark.parametrize("to", STATUSES)
def test_transition_table(db, frm, to):
    r = db.create_application_run("job1")
    put_in(db, r["id"], frm)
    if (frm, to) in LEGAL:
        assert db.transition_application_run(r["id"], to)["status"] == to
    else:
        with pytest.raises(st.IllegalTransition):
            db.transition_application_run(r["id"], to)
        assert db.get_application_run(r["id"])["status"] == frm


def test_terminal_states_get_finished_at(db):
    r = db.create_application_run("job1")
    put_in(db, r["id"], "failed")
    assert db.transition_application_run(r["id"], "stopped")["finished_at"]


def test_opening_a_gate_bumps_gate_seq_and_a_stale_decision_is_rejected(db):
    r = db.create_application_run("job1")
    put_in(db, r["id"], "running")
    g1 = db.open_application_gate(r["id"], "fix", ["company"])
    assert g1["status"] == "needs_you" and g1["gate_seq"] == 1
    with pytest.raises(st.StaleGate):
        db.decide_application_gate(r["id"], 0, {"company": "Acme"})
    q = db.decide_application_gate(r["id"], 1, {"company": "Acme"})
    assert q["status"] == "queued" and q["gate_kind"] is None
    put_in(db, r["id"], "running")
    g2 = db.open_application_gate(r["id"], "approval", [])
    assert g2["status"] == "awaiting_approval" and g2["gate_seq"] == 2


def test_the_second_device_deciding_the_same_gate_is_rejected(db):
    r = db.create_application_run("job1")
    put_in(db, r["id"], "running")
    db.open_application_gate(r["id"], "approval", [])
    db.decide_application_gate(r["id"], 1, {"action": "approve"})
    with pytest.raises(st.StaleGate):                        # idempotent: the same seq again is 409
        db.decide_application_gate(r["id"], 1, {"action": "approve"})
    assert db.get_application_run(r["id"])["status"] == "queued"


def test_one_active_run_per_job(db):
    a = db.create_application_run("job1")
    with pytest.raises(st.ApplicationRunActive) as e:
        db.create_application_run("job1")
    assert e.value.run["id"] == a["id"]
    assert db.create_application_run("job2")["id"] != a["id"]
    put_in(db, a["id"], "ready")
    assert db.create_application_run("job1")["id"] != a["id"]      # a finished run frees the job
    assert db.get_active_application_run("job1")["status"] == "queued"


def test_one_active_run_per_job_under_two_connections(path):
    results, barrier = [], threading.Barrier(2, timeout=30)
    stores = [JobStorage(path, user_id="user-a") for _ in range(2)]     # built here: no migration race in a thread

    def go(d):
        try:
            barrier.wait()
            results.append(("ok", d.create_application_run("job1")["id"]))
        except st.ApplicationRunActive:
            results.append(("dup", None))
        except Exception as exc:                                         # a failure must not hang the join
            results.append(("error", repr(exc)))

    ts = [threading.Thread(target=go, args=(d,)) for d in stores]
    [t.start() for t in ts]
    [t.join(timeout=60) for t in ts]
    assert sorted(k for k, _ in results) == ["dup", "ok"], results


def test_isolation_between_users(path):
    a = JobStorage(path, user_id="user-a")
    b = JobStorage(path, user_id="user-b")
    ra = a.create_application_run("job1")
    assert b.get_application_run(ra["id"]) is None
    assert b.get_active_application_run("job1") is None
    rb = b.create_application_run("job1")                          # the same job id, another user
    assert rb["id"] != ra["id"]
    assert b.add_application_version("job1", **{
        "run_id": rb["id"], "trigger": "first", "notes": None, "master_version": 1, "identity_version": 1,
        "page_count": 1, "rel_dir": "x", "pdf_sha256": "a" * 64, "docx_sha256": "b" * 64, "pdf_size": 1,
        "docx_size": 1, "lint_failed": [], "critique_unresolved": False, "summary": {}})["version"] == 1
    assert a.list_application_versions("job1") == []


# ── versions ───────────────────────────────────────────────────────────────

def test_versions_number_up_and_record_both_pins(db):
    r = db.create_application_run("job1")
    v1 = version(db, r)
    v2 = version(db, r, trigger="revision", notes="shorter please", rel_dir="cv_versions/user-a/job1/v2")
    assert (v1["version"], v2["version"]) == (1, 2)
    assert v1["master_version"] == 3 and v1["identity_version"] == 2 and v1["page_count"] == 2
    assert v2["trigger"] == "revision" and v2["notes"] == "shorter please"
    assert [v["version"] for v in db.list_application_versions("job1")] == [2, 1]
    assert db.get_application_version("job1", 1)["summary"] == {"roles": []}
    assert db.get_application_version("job1", 9) is None


def test_versions_are_immutable(db):
    r = db.create_application_run("job1")
    version(db, r)
    with db._conn() as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO application_versions (user_id, job_id, version, run_id, trigger, "
                         "rel_dir, pdf_sha256, docx_sha256, pdf_size, docx_size, summary, created_at) "
                         "VALUES ('user-a','job1',1,'x','first','d','a','b',1,1,'{}','t')")
    assert not hasattr(db, "update_application_version")


def test_exactly_one_approved_version_and_approved_version_is_recorded(db):
    r = db.create_application_run("job1")
    version(db, r)
    version(db, r, trigger="revision", rel_dir="v2")
    assert db.approve_application_version("job1", 1)["approved"] == 1
    with pytest.raises(st.AlreadyApproved):
        db.approve_application_version("job1", 2)
    with pytest.raises(st.AlreadyApproved):                         # even the same one: set once, never cleared
        db.approve_application_version("job1", 1)
    with db._conn() as conn:
        row = conn.execute("SELECT approved_version FROM job_applications WHERE user_id='user-a' AND job_id='job1'").fetchone()
    assert row["approved_version"] == 1


def test_approve_unknown_version_is_refused(db):
    with pytest.raises(st.VersionNotFound):
        db.approve_application_version("job1", 1)


def test_other_application_writes_never_null_approved_or_master_version(db):
    r = db.create_application_run("job1")
    version(db, r)
    db.approve_application_version("job1", 1)
    db.save_application("job1", "analysis", "letter", master_version=3)
    db.save_application("job1", "analysis 2", "letter 2")                 # no master_version this time
    with db._conn() as conn:
        row = conn.execute("SELECT approved_version, master_version FROM job_applications "
                           "WHERE user_id='user-a' AND job_id='job1'").fetchone()
    assert row["approved_version"] == 1 and row["master_version"] == 3


# ── heartbeat ──────────────────────────────────────────────────────────────

def test_cv_worker_heartbeat_uses_its_own_key(db):
    assert db.get_cv_worker_heartbeat() is None
    db.set_cv_worker_heartbeat("2026-12-16T10:00:00+00:00")
    assert db.get_cv_worker_heartbeat() == "2026-12-16T10:00:00+00:00"
    assert db.get_worker_heartbeat() is None
    assert db.get_config("cv_worker_heartbeat") == "2026-12-16T10:00:00+00:00"
