"""T002 — undo restores byte-identical state (cto B3, evals E3, loop-2)."""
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
            "SELECT status, notes FROM job_tracking WHERE job_id = ? AND user_id = ?",
            (job_id, db.user_id),
        ).fetchone()
    return h, i, (t["status"], t["notes"]) if t else None


def _make_job(db: JobStorage, job_id: str) -> None:
    # status_history has a FK to jobs(id) — a real job row is required.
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
    assert _state(db, "job-x")[2] == ("archived", "reason")
    db.undo_status_change("job-x", undo)
    assert _state(db, "job-x") == before  # byte-identical


def test_undo_prior_row_with_note_keeps_row(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-y")
    db.set_status("job-y", "queued", notes="interesting")
    before = _state(db, "job-y")
    undo = db.set_status_with_undo("job-y", "archived", notes="reason")
    db.undo_status_change("job-y", undo)
    assert _state(db, "job-y") == before  # row + note restored


def test_undo_note_saved_on_new_job_keeps_row_and_note(tmp_path):
    db = JobStorage(str(tmp_path / "db.sqlite"))
    _make_job(db, "job-z")
    db.set_note("job-z", "referred")  # creates a row (new, note), no history
    before = _state(db, "job-z")
    assert before == (0, 0, ("new", "referred"))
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
