"""Schema-drift migration tests (spec 049, cto C1–C7 / evals V1–V7).

Builds a drifted DB (a fresh ``_init_db`` with ``status_history`` and the four
``user_id`` tables drifted to match prod, plus the three legacy ``jobs``
columns), then exercises the diff, the collapse, the rebuild, the NULL census,
the audit CLI and the runtime guard. All on temp files — never the live DB.
"""
from __future__ import annotations

import os
import re
import sqlite3

import pytest

from core import schema_drift
from core.schema_drift import (
    SchemaDriftError,
    collapse_same_status,
    derive_declared,
    diff_live_schema,
    rebuild_drifted_tables,
)
from core.storage import JobStorage

MIGRATION_NAME = "schema_drift_rebuild_20261206"


# ── fixtures ──────────────────────────────────────────────────────────────────

def _declared() -> dict:
    fresh = JobStorage(":memory:")
    return derive_declared(fresh._memory_conn)


def _drift_status_history(conn):
    """Rebuild status_history to the drifted prod shape (id INT, nullable cols)."""
    conn.execute("DROP TABLE status_history")
    conn.execute("""CREATE TABLE status_history (
        id INT, user_id TEXT, job_id TEXT, status TEXT, changed_at TEXT
    )""")
    conn.execute("CREATE INDEX idx_status_history_job ON status_history (job_id, changed_at DESC)")
    conn.execute("CREATE INDEX idx_status_history_user ON status_history (user_id)")


def _make_user_id_nullable(conn, table):
    """Rebuild `table` with `user_id TEXT` (nullable) instead of `user_id TEXT NOT NULL`."""
    sql = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()[0]
    drifted = re.sub(r"user_id\s+TEXT\s+NOT\s+NULL", "user_id TEXT", sql, count=1)
    new = table + "_drifted"
    drifted = re.sub(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?" + table,
        "CREATE TABLE " + new,
        drifted, count=1, flags=re.IGNORECASE,
    )
    conn.execute(drifted)
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
    colsel = ", ".join(f'"{c}"' for c in cols)
    conn.execute(f'INSERT INTO "{new}" ({colsel}) SELECT {colsel} FROM "{table}"')
    conn.execute(f'DROP TABLE "{table}"')
    conn.execute(f'ALTER TABLE "{new}" RENAME TO "{table}"')


def _build_drifted_db(path: str) -> str:
    """Fresh _init_db, then drift the 5 tables + add the 3 legacy jobs columns."""
    db = JobStorage(path)
    uid = db.user_id
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        _drift_status_history(conn)
        for t in ("interactions", "contacts", "company_status_history", "search_profiles"):
            _make_user_id_nullable(conn, t)
        for col in ("company_country", "company_size", "industry_sector"):
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT")
        conn.execute(
            "INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
            "VALUES ('j1', 'Title', 'Co', 's', '2026-01-01', '2026-01-01')"
        )
        conn.commit()
    finally:
        conn.close()
    return uid


def _seed_status_history(path: str, rows):
    """Insert `(job_id, status, changed_at, user_id)` tuples (id stays NULL)."""
    conn = sqlite3.connect(path)
    conn.executemany(
        "INSERT INTO status_history (user_id, job_id, status, changed_at) VALUES (?,?,?,?)",
        rows,
    )
    conn.commit()
    conn.close()


def _status_history_count(path: str) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT COUNT(*) FROM status_history").fetchone()[0]
    finally:
        conn.close()


# ── collapse rule (T003) ──────────────────────────────────────────────────────

def test_collapse_keeps_first_of_each_run():
    rows = [
        {"job_id": "j1", "status": "new", "changed_at": "t1"},
        {"job_id": "j1", "status": "new", "changed_at": "t2"},          # dup
        {"job_id": "j1", "status": "archived", "changed_at": "t3"},
        {"job_id": "j1", "status": "archived", "changed_at": "t4"},     # dup
        {"job_id": "j1", "status": "new", "changed_at": "t5"},          # real alternation
        {"job_id": "j2", "status": "applied", "changed_at": "t6"},
        {"job_id": "j2", "status": "applied", "changed_at": "t7"},      # dup
    ]
    kept = collapse_same_status(rows)
    assert [(r["job_id"], r["status"]) for r in kept] == [
        ("j1", "new"), ("j1", "archived"), ("j1", "new"),
        ("j2", "applied"),
    ]
    assert kept[0]["changed_at"] == "t1"  # first (earliest) of the run


def test_collapse_is_per_job_not_global():
    # Rows from different jobs interleave (the backfill wrote them in batches):
    # the collapse must track "previous status" per job, not across the stream.
    rows = [
        {"job_id": "j1", "status": "new"},
        {"job_id": "j2", "status": "new"},
        {"job_id": "j1", "status": "new"},      # same job, same status → collapse
        {"job_id": "j2", "status": "archived"},
        {"job_id": "j1", "status": "archived"},
    ]
    kept = collapse_same_status(rows)
    assert [(r["job_id"], r["status"]) for r in kept] == [
        ("j1", "new"), ("j2", "new"), ("j2", "archived"), ("j1", "archived"),
    ]


# ── diff + allowlist (T002 / C3) ─────────────────────────────────────────────

def test_diff_flags_status_history_and_user_id_not_allowed_jobs(tmp_path):
    path = str(tmp_path / "drift.db")
    _build_drifted_db(path)

    conn = sqlite3.connect(path)
    try:
        drift = diff_live_schema(conn, _declared())
    finally:
        conn.close()

    kinds = {(d["table"], d["kind"], d.get("column"), d.get("index")) for d in drift}
    assert ("status_history", "column_type", "id", None) in kinds
    assert ("status_history", "column_pk", "id", None) in kinds
    assert ("status_history", "column_notnull", "user_id", None) in kinds
    assert ("contacts", "column_notnull", "user_id", None) in kinds
    # allowlisted jobs columns are NOT flagged as extra_column
    assert not any(d["table"] == "jobs" and d["kind"] == "extra_column" for d in drift)


# ── rebuild: status_history collapse + non-collapse identical (T004/T005) ─────

def test_rebuild_collapses_status_history_and_preserves_others(tmp_path):
    path = str(tmp_path / "drift.db")
    uid = _build_drifted_db(path)
    _seed_status_history(path, [
        (uid, "j1", "new", "t1"),
        (uid, "j1", "new", "t2"),
        (uid, "j1", "archived", "t3"),
        (uid, "j1", "archived", "t4"),
        (uid, "j1", "new", "t5"),
        (uid, "j2", "applied", "t6"),
        (uid, "j2", "applied", "t7"),
    ])

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        report = rebuild_drifted_tables(conn, _declared(), default_user_id=uid, collapse=True)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    # status_history collapsed: j1 -> new,archived,new (3) + j2 -> applied (1) = 4
    assert report["status_history"]["before"] == 7
    assert report["status_history"]["after"] == 4
    assert report["status_history"]["verified"] is True

    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM status_history").fetchone()[0] == 4
        # ids are real and 1..4 in rowid order
        rows = conn.execute("SELECT id, job_id, status FROM status_history ORDER BY id").fetchall()
        assert [r[0] for r in rows] == [1, 2, 3, 4]
        assert [(r[1], r[2]) for r in rows] == [("j1", "new"), ("j1", "archived"), ("j1", "new"), ("j2", "applied")]
        # no drift remains on status_history
        drift = diff_live_schema(conn, _declared())
        assert not any(d["table"] == "status_history" for d in drift)
    finally:
        conn.close()


def test_rebuild_non_collapse_table_identical(tmp_path):
    path = str(tmp_path / "drift.db")
    _build_drifted_db(path)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    # one contacts row with NULL user_id (backfilled) and NULL-free elsewhere
    conn.execute(
        "INSERT INTO contacts (id, user_id, company_id, first_name, is_current, is_unverified, first_seen_at, last_seen_at, created_at) "
        "VALUES (1, NULL, 1, 'Jane', 1, 0, '2026-01-01', '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        report = rebuild_drifted_tables(conn, _declared(), default_user_id="DU", collapse=True)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

    assert report["contacts"]["before"] == report["contacts"]["after"] == 1
    assert report["contacts"]["verified"] is True

    conn = sqlite3.connect(path)
    try:
        row = conn.execute("SELECT user_id, first_name FROM contacts WHERE id=1").fetchone()
        assert row == ("DU", "Jane")  # user_id backfilled
    finally:
        conn.close()


# ── idempotence (T006) ────────────────────────────────────────────────────────

def test_migration_idempotent(tmp_path):
    path = str(tmp_path / "drift.db")
    uid = _build_drifted_db(path)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        rebuild_drifted_tables(conn, _declared(), default_user_id=uid, collapse=True)
        conn.execute("INSERT INTO migrations (name, applied_at) VALUES (?, '2026-12-07')", (MIGRATION_NAME,))
        conn.execute("COMMIT")
    finally:
        conn.close()

    after_first = _status_history_count(path)

    # Second run is a no-op (no drift remains).
    conn = sqlite3.connect(path)
    try:
        assert diff_live_schema(conn, _declared()) == []
    finally:
        conn.close()
    assert _status_history_count(path) == after_first


# ── rollback (T007 / V2) ──────────────────────────────────────────────────────

def test_migration_rolls_back_on_mismatch(tmp_path, monkeypatch):
    path = str(tmp_path / "drift.db")
    uid = _build_drifted_db(path)
    _seed_status_history(path, [(uid, "j1", "new", "t1"), (uid, "j1", "new", "t2")])

    before = _status_history_count(path)  # 2

    def _noop(conn, table, d, *, default_user_id, collapse):
        pass  # skip the rebuild → verification mismatch (after != expected)

    monkeypatch.setattr(schema_drift, "_rebuild_table", _noop)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    raised = False
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            rebuild_drifted_tables(conn, _declared(), default_user_id=uid, collapse=True)
            conn.execute("COMMIT")
        except SchemaDriftError:
            conn.execute("ROLLBACK")
            raised = True
    finally:
        conn.close()

    assert raised
    assert _status_history_count(path) == before  # unchanged


# ── NULL census (T008 / V5) ───────────────────────────────────────────────────

def test_null_census_stops_on_non_user_id_null(tmp_path):
    path = str(tmp_path / "drift.db")
    uid = _build_drifted_db(path)
    _seed_status_history(path, [(uid, "j1", None, "t1")])  # NULL status

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        with pytest.raises(SchemaDriftError):
            rebuild_drifted_tables(conn, _declared(), default_user_id=uid, collapse=True)
        conn.execute("ROLLBACK")
    finally:
        conn.close()

    assert _status_history_count(path) == 1  # untouched


# ── audit CLI (T012) ──────────────────────────────────────────────────────────

def test_audit_exits_nonzero_on_drift(tmp_path):
    path = str(tmp_path / "drift.db")
    _build_drifted_db(path)
    import subprocess, sys
    r = subprocess.run(
        [sys.executable, "-m", "scripts.schema_drift_audit", "--db", path],
        capture_output=True, text=True,
    )
    assert r.returncode == 1
    assert "status_history" in r.stdout


def test_audit_exits_zero_on_fresh(tmp_path):
    path = str(tmp_path / "fresh.db")
    JobStorage(path)
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
        "VALUES ('j1', 'Title', 'Co', 's', '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()
    import subprocess, sys
    r = subprocess.run(
        [sys.executable, "-m", "scripts.schema_drift_audit", "--db", path],
        capture_output=True, text=True,
    )
    assert r.returncode == 0


# ── runtime guard (T013/T014) ─────────────────────────────────────────────────

def test_guard_warns_and_records_not_raises(tmp_path):
    path = str(tmp_path / "drift.db")
    _build_drifted_db(path)

    db = JobStorage(path)  # must not raise (warn-and-serve)
    with db._conn() as conn:
        flag = conn.execute("SELECT value FROM config WHERE key='schema_drift'").fetchone()
    assert flag is not None
    tables = set(flag["value"].split(","))
    assert tables == {"status_history", "contacts", "interactions", "company_status_history", "search_profiles"}


def test_guard_flag_clears_when_clean(tmp_path):
    path = str(tmp_path / "fresh.db")
    db = JobStorage(path)  # no drift → no flag
    with db._conn() as conn:
        flag = conn.execute("SELECT value FROM config WHERE key='schema_drift'").fetchone()
    assert flag is None


# ── spec 052 (A1): master_cv_versions and job_applications.master_version ────

def _seed_job(path):
    conn = sqlite3.connect(path)
    conn.execute("INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
                 "VALUES ('j1', 'Title', 'Co', 's', '2026-01-01', '2026-01-01')")
    conn.commit()
    conn.close()


def _audit(path):
    conn = sqlite3.connect(path)
    try:
        return diff_live_schema(conn, derive_declared(JobStorage(":memory:")._memory_conn))
    finally:
        conn.close()


def test_052_fresh_db_has_no_drift(tmp_path):
    path = str(tmp_path / "fresh052.db")
    JobStorage(path)
    _seed_job(path)
    assert _audit(path) == []


def test_052_pre_052_db_after_migration_has_no_drift(tmp_path):
    """A DB created before spec 052 (no table, no column) migrates to the declared schema."""
    path = str(tmp_path / "pre052.db")
    JobStorage(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE master_cv_versions")
    conn.execute("ALTER TABLE job_applications DROP COLUMN master_version")
    conn.commit()
    conn.close()
    _seed_job(path)
    assert {d["kind"] for d in _audit(path)} == {"missing_table", "missing_column"}   # the pre-052 shape drifts
    JobStorage(path)                                                                  # init runs the migration
    assert _audit(path) == []
