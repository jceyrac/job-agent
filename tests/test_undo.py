"""T002 — undo restores byte-identical state (cto B3/I1/I2, evals E3, loop-2)."""
from datetime import datetime, timedelta, timezone

import pytest

from core.storage import JobStorage


def _state(db: JobStorage, job_id: str):
    """(history count, interaction count, tracking row or None)."""
    with db._conn() as conn:
        h = conn.execute(
            "SELECT COUNT(*) FROM status_history WHERE job_id = ? AND user_id = ?",
            (job_id, db.user_id),
        ).fetchone()[0]
        i = conn.execute(
            "SELECT COUNT(*) FROM interactions WHERE job_id = ? AND user_id = ?",
            (job_id, db.user_id),
        ).fetchone()[0]
        t = conn.execute(
            "SELECT status, notes, changed_at FROM job_tracking WHERE job_id = ? AND user_id = ?",
            (job_id, db.user_id),
        ).fetchone()
    return h, i, (t["status"], t["notes"], t["changed_at"]) if t else None


def _make_job(db: JobStorage, job_id: str) -> None:
    with db._conn() as conn:
        conn.execute(
            "INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
            "VALUES (?, 'T', 'C', 'board', '2026-01-01', '2026-01-02')",
            (job_id,),
        )


def test_undo_no_prior_row_deletes_row(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-x")
    before = _state(db, "job-x")
    assert before == (0, 0, None)
    undo = db.set_status_with_undo("job-x", "archived", notes="reason")
    assert undo is not None
    assert _state(db, "job-x")[2][:2] == ("archived", "reason")
    db.undo_status_change("job-x", undo)
    assert _state(db, "job-x") == before  # byte-identical (row deleted)


def test_undo_prior_row_with_note_keeps_row(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-y")
    db.set_status("job-y", "queued", notes="interesting")
    before = _state(db, "job-y")
    undo = db.set_status_with_undo("job-y", "archived", notes="reason")
    db.undo_status_change("job-y", undo)
    assert _state(db, "job-y") == before  # row + note + changed_at restored


def test_undo_note_saved_on_new_job_keeps_row_and_note(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-z")
    db.set_note("job-z", "referred")
    before = _state(db, "job-z")
    assert before[0] == 0 and before[2][:2] == ("new", "referred")
    undo = db.set_status_with_undo("job-z", "archived", notes="reason")
    db.undo_status_change("job-z", undo)
    assert _state(db, "job-z") == before  # had_row=true → row + note kept


def test_undo_idempotent_returns_none(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-w")
    db.set_status("job-w", "queued")
    assert db.set_status_with_undo("job-w", "queued") is None


def test_undo_changed_elsewhere_raises(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-v")
    undo = db.set_status_with_undo("job-v", "archived", notes="reason")
    db.set_status("job-v", "queued")  # newer history row
    with pytest.raises(ValueError):
        db.undo_status_change("job-v", undo)


# ── I1: the client is not trusted ───────────────────────────────────────────

def test_undo_forged_previous_status_raises(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-a")
    undo = db.set_status_with_undo("job-a", "archived", notes="reason")
    undo["previous"]["status"] = "offer"  # forged — bypasses the graph
    with pytest.raises(ValueError):
        db.undo_status_change("job-a", undo)
    # nothing changed
    assert _state(db, "job-a")[2][:2] == ("archived", "reason")


def test_undo_history_id_required(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-f")
    db.set_status("job-f", "queued")
    before = _state(db, "job-f")
    with pytest.raises(ValueError):
        db.undo_status_change("job-f", {
            "history_id": None,
            "interaction_id": None,
            "previous": {"status": "offer", "notes": None, "had_row": True, "changed_at": None},
        })
    assert _state(db, "job-f") == before  # nothing changed (I1b)


def test_undo_forged_had_row_raises(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-b")
    db.set_status("job-b", "queued")  # a row + history existed before
    undo = db.set_status_with_undo("job-b", "archived", notes="reason")
    undo["previous"]["had_row"] = False  # forged — there was an earlier row
    with pytest.raises(ValueError):
        db.undo_status_change("job-b", undo)


def test_undo_too_old_raises(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-c")
    undo = db.set_status_with_undo("job-c", "archived", notes="reason")
    old = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
    with db._conn() as conn:
        conn.execute(
            "UPDATE status_history SET changed_at = ? WHERE id = ?",
            (old, undo["history_id"]),
        )
    with pytest.raises(ValueError):
        db.undo_status_change("job-c", undo)


def test_undo_restores_changed_at(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-d")
    db.set_status("job-d", "queued", notes="interesting")
    before_changed_at = _state(db, "job-d")[2][2]
    undo = db.set_status_with_undo("job-d", "archived", notes="reason")
    db.undo_status_change("job-d", undo)
    assert _state(db, "job-d")[2][2] == before_changed_at  # I2


def test_note_does_not_bump_changed_at(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-e")
    db.set_status("job-e", "queued")
    before = _state(db, "job-e")[2][2]
    db.set_note("job-e", "edited note")
    assert _state(db, "job-e")[2][2] == before  # I6
