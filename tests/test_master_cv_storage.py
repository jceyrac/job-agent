"""Master CV storage (spec 052, T006): versions, concurrency, no-op, isolation, master_version."""

import copy
import json
import os
import sqlite3
import threading

import pytest

from core import master_cv as mc
from core.storage import JobStorage

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")


@pytest.fixture
def content():
    with open(FIXTURE, encoding="utf-8") as f:
        return mc.from_legacy(json.load(f))


@pytest.fixture
def db(tmp_path):
    return JobStorage(str(tmp_path / "m.db"), user_id="user-a")


def edited(content, text):
    c = copy.deepcopy(content)
    c["roles"][0]["bullets"][0]["text"] = text
    return c


def test_nothing_before_import(db):
    assert db.get_master_cv() is None
    assert db.list_master_cv_versions() == []


def test_import_creates_version_one_as_migration(db, content):
    row = db.import_master_cv(content)
    assert row["version"] == 1 and row["author"] == "migration" and row["based_on"] is None
    assert row["summary"] == "Initial version"
    got = db.get_master_cv()
    assert got["version"] == 1 and got["content"] == content
    assert got["export_sha256"] == mc.export_sha256(content)
    assert got["size_bytes"] > 0


def test_import_refuses_when_any_version_exists(db, content):
    db.import_master_cv(content)
    with pytest.raises(mc.MasterCVExists):
        db.import_master_cv(content)
    assert len(db.list_master_cv_versions()) == 1


def test_save_chain_and_pinned_reads(db, content):
    db.import_master_cv(content)
    v2, created = db.save_master_cv(1, edited(content, "second"), "app")
    assert created and v2["version"] == 2 and v2["based_on"] == 1 and v2["author"] == "app"
    v3, _ = db.save_master_cv(2, edited(content, "third"), "app")
    assert v3["version"] == 3
    assert db.get_master_cv()["version"] == 3
    assert db.get_master_cv(1)["content"] == content                     # immutable history
    assert db.get_master_cv(2)["content"]["roles"][0]["bullets"][0]["text"] == "second"
    assert [v["version"] for v in db.list_master_cv_versions()] == [3, 2, 1]
    assert "content" not in db.list_master_cv_versions()[0]
    assert db.get_master_cv(99) is None


def test_save_fills_missing_ids_and_computes_summary_without_text(db, content):
    db.import_master_cv(content)
    c = copy.deepcopy(content)
    c["roles"][0]["bullets"].append({"text": "brand new SENTINEL-052", "use": "always"})
    v2, _ = db.save_master_cv(1, c, "app")
    new = [b for b in v2["content"]["roles"][0]["bullets"] if b["text"].startswith("brand new")][0]
    assert new["id"] and "SENTINEL-052" not in v2["summary"]
    assert "Role 1: 1 bullet added" in v2["summary"]


def test_stale_save_conflicts_and_writes_nothing(db, content):
    db.import_master_cv(content)
    db.save_master_cv(1, edited(content, "winner"), "app")
    with pytest.raises(mc.MasterCVConflict) as exc:
        db.save_master_cv(1, edited(content, "loser"), "app")
    assert exc.value.current_version == 2
    assert len(db.list_master_cv_versions()) == 2


def test_identical_content_is_a_noop_even_with_a_stale_based_on(db, content):
    """S4: the no-op test runs before the conflict test."""
    db.import_master_cv(content)
    v2, _ = db.save_master_cv(1, edited(content, "same"), "app")
    row, created = db.save_master_cv(1, v2["content"], "app")            # stale based_on, same content
    assert created is False and row["version"] == 2
    assert len(db.list_master_cv_versions()) == 2


def test_save_without_a_master_raises_missing(db, content):
    with pytest.raises(mc.MasterCVMissing):
        db.save_master_cv(1, content, "app")


def test_concurrent_saves_one_winner_one_conflict(tmp_path, content):
    path = str(tmp_path / "c.db")
    JobStorage(path, user_id="user-a").import_master_cv(content)
    stores = [JobStorage(path, user_id="user-a") for _ in range(2)]   # built before the threads start
    barrier = threading.Barrier(2, timeout=10)
    results = []

    def worker(store, text):
        try:
            barrier.wait()
            results.append(("ok", store.save_master_cv(1, edited(content, text), "app")[0]["version"]))
        except mc.MasterCVConflict as exc:
            results.append(("conflict", exc.current_version))
        except Exception as exc:  # surface anything else instead of hanging the test
            results.append(("error", type(exc).__name__))

    threads = [threading.Thread(target=worker, args=(s, t)) for s, t in zip(stores, ("one", "two"))]
    [t.start() for t in threads]
    [t.join(timeout=30) for t in threads]
    assert sorted(r[0] for r in results) == ["conflict", "ok"], results
    assert len(JobStorage(path, user_id="user-a").list_master_cv_versions()) == 2   # SC-003


def test_versions_are_immutable_in_the_api_surface():
    forbidden = [n for n in dir(JobStorage) if "master_cv" in n and any(w in n for w in ("update", "delete", "remove", "drop"))]
    assert forbidden == []


def test_user_isolation(tmp_path, content):
    path = str(tmp_path / "i.db")
    a, b = JobStorage(path, user_id="user-a"), JobStorage(path, user_id="user-b")
    a.import_master_cv(content)
    assert b.get_master_cv() is None and b.list_master_cv_versions() == []
    b.import_master_cv(edited(content, "b's own"))                        # b gets its own v1
    assert a.get_master_cv()["content"] == content
    assert b.get_master_cv()["version"] == 1


# ── master_version on applications (FR-006, S5) ──────────────────────────────

def _job(db):
    conn = sqlite3.connect(db.db_path)
    conn.execute("INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
                 "VALUES ('j1', 'T', 'C', 's', '2026-01-01', '2026-01-01')")
    conn.commit()
    conn.close()


def test_master_version_stored_and_never_nulled_by_other_writes(db):
    _job(db)
    db.save_application("j1", "analysis", "letter", master_version=3)
    assert db.get_application("j1")["master_version"] == 3
    db.save_application("j1", "analysis 2", "letter 2")                  # omitted: must not null it
    assert db.get_application("j1")["master_version"] == 3
    db.save_application("j1", "analysis 3", "letter 3", master_version=4)
    assert db.get_application("j1")["master_version"] == 4


def test_old_application_rows_have_null_master_version(db):
    _job(db)
    db.save_application("j1", "a", "b")
    assert db.get_application("j1")["master_version"] is None


# ── schema declaration and drift (A1) ────────────────────────────────────────

def test_schema_declares_the_new_table_and_column():
    from core import storage
    assert "master_cv_versions" in storage.SCHEMA
    assert "master_version" in storage.SCHEMA.split("CREATE TABLE IF NOT EXISTS job_applications")[1].split(");")[0]


def test_save_validates_after_the_conflict_test(tmp_path):
    """S4: identical -> no-op, stale -> conflict, invalid -> MasterCVInvalid, nothing written."""
    import copy as _copy
    s = JobStorage(str(tmp_path / "v.db"))
    base = mc.from_legacy(json.load(open(FIXTURE, encoding="utf-8")))
    s.import_master_cv(base)
    bad = _copy.deepcopy(s.get_master_cv()["content"])
    bad["profile"] = "x — y"
    with pytest.raises(mc.MasterCVInvalid) as e:
        s.save_master_cv(1, bad, "app")
    assert e.value.errors and "x" not in str(e.value.errors[0]["message"])
    s.save_master_cv(1, {**_copy.deepcopy(s.get_master_cv()["content"]), "title": "T2"}, "app")
    with pytest.raises(mc.MasterCVConflict):
        s.save_master_cv(1, bad, "app")                     # stale beats invalid
    assert len(s.list_master_cv_versions()) == 2
