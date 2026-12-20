"""Spec 051/057 — platform-side LinkedIn schedule state (no cooldown since 057) and the known-URL read.

`get_source_schedule` / `record_source_run` / `get_known_urls` on `JobStorage`;
the scraper never touches these (Constitution VIII).
"""
from __future__ import annotations

import pytest

from core.storage import JobStorage

TODAY = "2026-12-15"
KEYS = ("scraper.linkedin.last_run_date", "scraper.linkedin.cooldown", "scraper.linkedin.last_outcome")


@pytest.fixture
def db(tmp_path):
    return JobStorage(str(tmp_path / "t.db"))


def _cfg(db):
    return {k: db.get_config(k) for k in KEYS}


# ── get_source_schedule ─────────────────────────────────────────────────────

def test_schedule_runs_when_no_state(db):
    assert db.get_source_schedule("linkedin", today=TODAY) == {"run": True, "reason": None}


def test_schedule_already_ran_today(db):
    db.set_config(KEYS[0], TODAY)
    assert db.get_source_schedule("linkedin", today=TODAY) == {"run": False, "reason": "already_ran_today"}


def test_schedule_midnight_rollover_runs_again(db):
    db.set_config(KEYS[0], "2026-12-14")
    assert db.get_source_schedule("linkedin", today=TODAY)["run"] is True


def test_a_stale_cooldown_key_is_ignored(db):
    """Spec 057 FR-002: a leftover `cooldown=pending` (written by 051) never blocks a run."""
    db.set_config(KEYS[0], "2026-12-14")
    db.set_config(KEYS[1], "pending")
    assert db.get_source_schedule("linkedin", today=TODAY) == {"run": True, "reason": None}


def test_stale_cooldown_does_not_hide_the_once_a_day_gate(db):
    db.set_config(KEYS[0], TODAY)
    db.set_config(KEYS[1], "pending")
    assert db.get_source_schedule("linkedin", today=TODAY)["reason"] == "already_ran_today"


def test_schedule_unparsable_date_is_treated_as_absent(db):
    db.set_config(KEYS[0], "not-a-date")
    assert db.get_source_schedule("linkedin", today=TODAY) == {"run": True, "reason": None}


def test_schedule_default_today_is_utc(db):
    from datetime import datetime, timezone
    db.set_config(KEYS[0], datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    assert db.get_source_schedule("linkedin")["reason"] == "already_ran_today"


def test_schedule_unknown_source_is_rejected(db):
    with pytest.raises(ValueError):
        db.get_source_schedule("indeed", today=TODAY)


# ── record_source_run ───────────────────────────────────────────────────────

def test_record_completed_sets_date_and_outcome_only(db):
    db.record_source_run("linkedin", "completed", today=TODAY, detail="searches=25 new_desc=7")
    c = _cfg(db)
    assert c[KEYS[0]] == TODAY and c[KEYS[1]] is None
    assert c[KEYS[2]].startswith("completed 2026-12-15") and "new_desc=7" in c[KEYS[2]]


def test_record_stopped_writes_the_date_and_outcome_only_no_cooldown(db):
    db.record_source_run("linkedin", "stopped_429", today=TODAY, detail="at search 9/29")
    c = _cfg(db)
    assert c[KEYS[0]] == TODAY and c[KEYS[1]] is None
    assert c[KEYS[2]].startswith("stopped_429 2026-12-15")


def test_record_completed_deletes_a_leftover_cooldown_key(db):
    db.set_config(KEYS[1], "pending")
    db.record_source_run("linkedin", "completed", today=TODAY)
    assert db.get_config(KEYS[1]) is None


def test_record_stopped_leaves_a_leftover_cooldown_key_alone(db):
    db.set_config(KEYS[1], "pending")
    db.record_source_run("linkedin", "stopped_429", today=TODAY)
    assert db.get_config(KEYS[1]) == "pending"           # ignored, not written, not needed


def test_record_skipped_cooldown_clears_the_flag(db):
    db.record_source_run("linkedin", "stopped_429", today="2026-12-14")
    db.record_source_run("linkedin", "skipped_cooldown", today=TODAY)
    c = _cfg(db)
    assert c[KEYS[0]] == TODAY and c[KEYS[1]] in (None, "")
    assert db.get_source_schedule("linkedin", today=TODAY)["reason"] == "already_ran_today"
    assert db.get_source_schedule("linkedin", today="2026-12-16")["run"] is True


def test_a_stop_costs_only_that_run(db):
    db.record_source_run("linkedin", "stopped_429", today="2026-12-15")     # day D
    assert db.get_source_schedule("linkedin", today="2026-12-15")["reason"] == "already_ran_today"
    assert db.get_source_schedule("linkedin", today="2026-12-16") == {"run": True, "reason": None}   # D+1 runs


def test_record_unknown_source_or_outcome_rejected(db):
    with pytest.raises(ValueError):
        db.record_source_run("indeed", "completed", today=TODAY)
    with pytest.raises(ValueError):
        db.record_source_run("linkedin", "exploded", today=TODAY)


def test_record_replay_same_day_is_idempotent(db):
    db.record_source_run("linkedin", "stopped_429", today=TODAY)
    before = _cfg(db)
    db.record_source_run("linkedin", "stopped_429", today=TODAY)
    assert _cfg(db) == before


# ── get_known_urls ──────────────────────────────────────────────────────────

def _post(n, source="LinkedIn", desc="a real description", url=None):
    return {"source": source, "title": f"PM {n}", "company": f"Co{n}",
            "url": url or f"https://www.linkedin.com/jobs/view/{4000000000 + n}?trk=public_jobs",
            "location": "Zurich", "description": desc}


def _age(db, url_id, days):
    with db._conn() as conn:
        conn.execute("UPDATE jobs SET last_seen = datetime('now', ?) WHERE url LIKE ?",
                     (f"-{days} days", f"%{url_id}%"))


def test_known_urls_canonical_form_and_filters(db):
    db.ingest_batch([_post(1), _post(2, desc=""), _post(3, desc=None), _post(4, source="Indeed",
                     url="https://ch.indeed.com/viewjob?jk=zzz"), _post(5)])
    urls = db.get_known_urls("linkedin")
    assert set(urls) == {"https://www.linkedin.com/jobs/view/4000000001",
                         "https://www.linkedin.com/jobs/view/4000000005"}


def test_known_urls_window_and_newest_first(db):
    db.ingest_batch([_post(1), _post(2), _post(3)])
    _age(db, 4000000001, 20)   # outside 14 days
    _age(db, 4000000002, 5)
    urls = db.get_known_urls("linkedin")
    assert urls == ["https://www.linkedin.com/jobs/view/4000000003",
                    "https://www.linkedin.com/jobs/view/4000000002"]


def test_known_urls_cap(db):
    db.ingest_batch([_post(i) for i in range(1, 6)])
    assert len(db.get_known_urls("linkedin", limit=3)) == 3


def test_known_urls_unknown_source_is_rejected(db):
    with pytest.raises(ValueError):
        db.get_known_urls("indeed")


# ── E1 (evals T033): an empty stored description is filled on re-ingest ─────

def _li_job(n, desc):
    return {"source": "LinkedIn", "title": f"PM {n}", "company": f"Co{n}",
            "url": f"https://www.linkedin.com/jobs/view/{4200000000 + n}", "location": "Zurich",
            "description": desc, "description_md": None if not desc else f"## R\n- {desc}"}


def _description(db, n):
    with db._conn() as conn:
        return conn.execute("SELECT description FROM jobs WHERE url LIKE ?",
                            (f"%{4200000000 + n}",)).fetchone()["description"]


def test_empty_description_is_filled_on_reingest_via_ingest_batch(db):
    db.ingest_batch([_li_job(1, "")])
    assert db.get_known_urls("linkedin") == []                # empty description: still unknown
    db.ingest_batch([_li_job(1, "a real description")])
    assert _description(db, 1) == "a real description"
    assert db.get_known_urls("linkedin") == [f"https://www.linkedin.com/jobs/view/{4200000001}"]


def test_empty_description_is_filled_on_reingest_via_direct_save(db):
    from core.models import JobPosting
    def post(desc):
        return JobPosting(source="LinkedIn", title="PM 2", company="Co2", location="Zurich",
                          url=f"https://www.linkedin.com/jobs/view/{4200000002}", description=desc)
    db.save_unscored(post(None))
    assert db.get_known_urls("linkedin") == []
    db.save_unscored(post("a real description"))
    assert _description(db, 2) == "a real description"
    assert len(db.get_known_urls("linkedin")) == 1


def test_non_empty_description_is_never_overwritten(db):
    db.ingest_batch([_li_job(3, "first")])
    db.ingest_batch([_li_job(3, "second")])
    assert _description(db, 3) == "first"


def test_empty_description_filled_through_the_api_batch(api_env):
    from tests.test_api_ingest import _auth
    h = _auth(api_env.make_token(["ingest"]))
    api_env.client.post("/v1/ingest/batch", json=[_li_job(4, "")], headers=h)
    assert api_env.db.get_known_urls("linkedin") == []
    r = api_env.client.post("/v1/ingest/batch", json=[_li_job(4, "now described")], headers=h)
    assert r.status_code == 200
    assert _description(api_env.db, 4) == "now described"
    assert api_env.db.get_known_urls("linkedin") == [f"https://www.linkedin.com/jobs/view/{4200000004}"]
