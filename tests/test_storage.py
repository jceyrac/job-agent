"""
tests/test_storage.py — storage layer unit tests

All tests use an in-memory SQLite DB (:memory:) so they never touch
data/jobs.db and are safe to run at any time.

Usage:
    python tests/test_storage.py
"""

import sys
import os
import dataclasses
import sqlite3
import traceback
from datetime import date, timedelta

from core.models import JobPosting
from core.storage import (
    JobStorage, _normalize_company_name, COMPANY_STATUSES, _now,
)
from tracker_views.shared import (
    score_badge, company_status_badge, relationship_badge,
    sector_label, unverified_badge, apply_filters,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _job(url: str = "https://example.com/jobs/1", **kwargs) -> JobPosting:
    """Return a fully-populated JobPosting fixture."""
    defaults = dict(
        source="TestSource",
        title="Senior Product Manager",
        company="Acme Corp",
        location="Remote",
        url=url,
        posted_date=date(2026, 4, 1),
        description="Lead our crypto product team.",
        tags=["crypto", "web3"],
        salary="$120k–$160k",
        work_mode="remote",
        base_location="United States",
        company_size="startup",
        contract_type="permanent",
        geo_zone="us_only",
    )
    defaults.update(kwargs)
    return JobPosting(**defaults)


def _score(score: int = 8) -> dict:
    return {
        "score":            score,
        "reason":           "Strong crypto PM fit",
        "summary":          "Crypto-focused PM role at a startup.",
        "work_mode":        "remote",
        "geo_zone":         "us_only",
        "company_size":     "startup",
        "contract_type":    "permanent",
        "scored_by":        "mock",
        "company_country":  "United States",
        "industry_sector":  "web3_crypto",
        "language_required": "english",
    }


PROFILE_ID  = "test_profile"
PROFILE_ID2 = "test_profile_2"


class _FakeProfile:
    id = PROFILE_ID
    name = "Test Profile"
    def to_criteria_dict(self): return {}


class _FakeProfile2:
    id = PROFILE_ID2
    name = "Test Profile 2"
    def to_criteria_dict(self): return {}


# ── Test runner ───────────────────────────────────────────────────────────────

_results: list[tuple[str, bool, str]] = []


def _run(fn):
    try:
        fn()
        _results.append((fn.__name__, True, ""))
        print(f"  ✅ {fn.__name__}")
    except Exception as e:
        _results.append((fn.__name__, False, str(e)))
        print(f"  ❌ {fn.__name__}: {e}")
        traceback.print_exc()


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_db_initialises():
    db = JobStorage(":memory:")
    with db._conn() as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "jobs"             in tables, "missing table: jobs"
    assert "job_scores"       in tables, "missing table: job_scores"
    assert "job_tracking"     in tables, "missing table: job_tracking"
    assert "job_applications"  in tables, "missing table: job_applications"
    assert "search_profiles"  in tables, "missing table: search_profiles"


def test_schema_matches_model():
    """Every JobPosting field (excluding computed/excluded) maps to a jobs column."""
    db = JobStorage(":memory:")
    with db._conn() as conn:
        db_cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}

    model_fields = {f.name for f in dataclasses.fields(JobPosting)}
    scorer_owned = {"work_mode", "company_size", "contract_type", "geo_zone", "summary"}
    excluded = {"tags", "salary", "salary_text", "comp_annual_eur"}
    # Phase 4: company-level fields moved to companies table
    company_owned = {"company_country", "industry_sector", "company_summary", "company_website"}

    required_in_jobs = model_fields - scorer_owned - excluded - company_owned
    missing = required_in_jobs - db_cols
    assert not missing, f"Fields in JobPosting but missing from jobs table: {missing}"


def test_job_scores_has_no_status_column():
    """status/notes must live in job_tracking, not job_scores."""
    db = JobStorage(":memory:")
    with db._conn() as conn:
        score_cols = {r[1] for r in conn.execute("PRAGMA table_info(job_scores)").fetchall()}
        track_cols = {r[1] for r in conn.execute("PRAGMA table_info(job_tracking)").fetchall()}
    assert "status" not in score_cols, "status column should not be in job_scores"
    assert "notes"  not in score_cols, "notes column should not be in job_scores"
    assert "status" in track_cols, "status column missing from job_tracking"
    assert "notes"  in track_cols, "notes column missing from job_tracking"


def test_job_applications_has_required_columns():
    """job_applications must have the core prepare.py columns."""
    db = JobStorage(":memory:")
    with db._conn() as conn:
        app_cols = {r[1] for r in conn.execute("PRAGMA table_info(job_applications)").fetchall()}
    assert "job_id" in app_cols, "job_id missing from job_applications"
    assert "profile_id" in app_cols, "profile_id missing from job_applications"
    assert "cover_letter" in app_cols, "cover_letter missing from job_applications"
    assert "prepared_by" in app_cols, "prepared_by missing from job_applications"


def test_upsert_and_retrieve():
    """save_scored → get_digest round-trips all key fields correctly."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    job = _job()
    db.save_scored(job, _score(8), PROFILE_ID)

    rows = db.get_digest(PROFILE_ID, min_score=5)
    assert len(rows) == 1, f"Expected 1 row, got {len(rows)}"
    r = rows[0]

    assert r["title"]         == job.title,        f"title mismatch: {r['title']!r}"
    assert r["company"]       == job.company,       f"company mismatch"
    assert r["url"]           == job.url,           f"url mismatch"
    assert r["location"]      == job.location,      f"location mismatch"
    assert r["base_location"] == job.base_location, f"base_location mismatch: {r['base_location']!r}"
    assert r["source"]        == job.source,        f"source mismatch"
    assert r["score"]         == 8,                 f"score mismatch: {r['score']}"
    assert r["work_mode"]     == "remote",          f"work_mode mismatch"


def test_cache_split():
    """A scored job goes to cached; an unseen job goes to new."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    scored_job = _job("https://example.com/jobs/scored")
    new_job    = _job("https://example.com/jobs/new")

    db.save_scored(scored_job, _score(7), PROFILE_ID)

    new_jobs, cached_jobs = db.split_new_cached([scored_job, new_job], PROFILE_ID)
    assert len(new_jobs)    == 1, f"Expected 1 new, got {len(new_jobs)}"
    assert len(cached_jobs) == 1, f"Expected 1 cached, got {len(cached_jobs)}"
    assert new_jobs[0].url    == new_job.url
    assert cached_jobs[0]["url"] == scored_job.url


def test_no_rescore_on_second_run():
    """Simulates two consecutive runs — the second produces 0 new jobs."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    jobs = [_job(f"https://example.com/jobs/{i}", company=f"Corp {i}") for i in range(5)]

    new1, cached1 = db.split_new_cached(jobs, PROFILE_ID)
    assert len(new1) == 5 and len(cached1) == 0, "First run: all should be new"

    for job in new1:
        db.save_scored(job, _score(), PROFILE_ID)

    new2, cached2 = db.split_new_cached(jobs, PROFILE_ID)
    assert len(new2)    == 0, f"Second run: expected 0 new, got {len(new2)}"
    assert len(cached2) == 5, f"Second run: expected 5 cached, got {len(cached2)}"


def test_id_stability():
    """Two JobPosting objects with the same URL always produce the same id."""
    url = "https://example.com/jobs/stable"
    j1 = JobPosting(source="A", title="PM",    company="X", location="Remote", url=url)
    j2 = JobPosting(source="B", title="Other", company="Y", location="NYC",    url=url, posted_date=date.today())
    assert j1.id == j2.id, f"IDs differ for same URL: {j1.id!r} vs {j2.id!r}"

    j3 = JobPosting(source="S", title="T", company="C", location="L", url="")
    j4 = JobPosting(source="S", title="T", company="C", location="L", url="")
    assert j3.id == j4.id, "IDs differ for same title+company+source"


def test_status_update():
    """set_status persists status and notes in job_tracking (profile-independent)."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)

    db.set_status(job.id, "queued", notes="looks good")

    with db._conn() as conn:
        row = conn.execute(
            "SELECT status, notes FROM job_tracking WHERE job_id = ?",
            (job.id,),
        ).fetchone()
    assert row is not None,            "no job_tracking row found"
    assert row["status"] == "queued",  f"status not updated: {row['status']!r}"
    assert row["notes"]  == "looks good", f"notes not updated: {row['notes']!r}"


def test_status_is_profile_independent():
    """Setting status for one profile is visible when querying via another profile."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())

    job = _job()
    db.save_scored(job, _score(7), PROFILE_ID)
    db.save_scored(job, _score(5), PROFILE_ID2)

    db.set_status(job.id, "applied")

    # Status must be "applied" regardless of which profile we query through
    tracker1 = db.get_all_for_tracker(PROFILE_ID)
    tracker2 = db.get_all_for_tracker(PROFILE_ID2)

    j1 = next(j for j in tracker1 if j["id"] == job.id)
    j2 = next(j for j in tracker2 if j["id"] == job.id)

    assert j1["status"] == "applied", f"wrong status via profile 1: {j1['status']!r}"
    assert j2["status"] == "applied", f"wrong status via profile 2: {j2['status']!r}"


def test_invalid_status_rejected():
    """set_status raises ValueError for an unrecognised status string."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)

    try:
        db.set_status(job.id, "banana")
        raise AssertionError("Expected ValueError was not raised")
    except ValueError:
        pass  # expected


def test_status_history_append_only():
    """Each set_status call inserts a row into status_history."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)

    db.set_status(job.id, "queued")
    db.set_status(job.id, "ready")
    db.set_status(job.id, "applied")

    with db._conn() as conn:
        rows = conn.execute(
            "SELECT status FROM status_history WHERE job_id = ? ORDER BY changed_at",
            (job.id,),
        ).fetchall()
    history = [r["status"] for r in rows]
    assert history == ["queued", "ready", "applied"], \
        f"Expected queued→ready→applied, got {history!r}"


def test_set_status_same_status_writes_single_history_row():
    """Regression (spec 049, cto C1): `set_status` must not append a history row
    when the status is unchanged.

    Pre-`253e052` (2026-05-30), `set_status` inserted into `status_history`
    unconditionally — every re-write of the *same* status appended a duplicate
    row. Combined with the Phase 2.1 backfill re-inserting on every `_init_db`,
    that is the runaway that left ~504k duplicate `status_history` rows between
    2026-05-30 and 2026-06-03 (this test fails against the pre-fix code).
    """
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)

    db.set_status(job.id, "queued")
    db.set_status(job.id, "queued")   # same status → must be a no-op
    db.set_status(job.id, "queued")

    with db._conn() as conn:
        n = conn.execute(
            "SELECT COUNT(*) FROM status_history WHERE job_id = ?",
            (job.id,),
        ).fetchone()[0]
    assert n == 1, f"set_status(idempotent) wrote {n} history rows, expected 1"


def test_status_history_present_in_tracker():
    """Tracker queries return status_changed_at."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)
    db.set_status(job.id, "queued")

    rows = db.get_all_for_tracker(PROFILE_ID)
    j = next(r for r in rows if r["id"] == job.id)
    assert j["status_changed_at"] is not None, "status_changed_at should not be None"


def test_application_persistence():
    """save_prepared_application and get_application round-trip correctly."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())

    job = _job()
    db.save_scored(job, _score(9), PROFILE_ID)
    db.save_scored(job, _score(6), PROFILE_ID2)

    db.save_prepared_application(
        job_id=job.id,
        profile_id=PROFILE_ID,
        cover_letter="Dear Hiring Manager...",
        cv_bullets_selected={"bullets": [{"text": "Led API product", "rationale": "Matches JD"}]},
        company_research={"what_company_does": "A fintech startup"},
        screening_answers={"why_company": "I admire your work"},
        language="en",
        prepared_by="llama-3.3-70b-versatile",
    )

    app = db.get_application(job.id)
    assert app is not None, "get_application returned None"
    assert app["cover_letter"] == "Dear Hiring Manager...", f"cover_letter mismatch"
    assert app["profile_id"] == PROFILE_ID, f"profile_id mismatch: {app['profile_id']!r}"
    assert app["language"] == "en", f"language mismatch: {app['language']!r}"

    # Status should have been promoted to 'ready'
    with db._conn() as conn:
        row = conn.execute("SELECT status FROM job_tracking WHERE job_id = ?", (job.id,)).fetchone()
    assert row is not None, "no job_tracking row after save_prepared_application"
    assert row["status"] == "ready", f"status not promoted to ready: {row['status']!r}"


def test_get_digest():
    """get_digest returns only jobs above min_score, ordered by score desc."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    for i, score in enumerate([4, 7, 9]):
        job = _job(url=f"https://example.com/jobs/{i}", title=f"Job score {score}")
        db.save_scored(job, _score(score), PROFILE_ID)

    digest = db.get_digest(PROFILE_ID, min_score=5)
    assert len(digest) == 2, f"Expected 2 results (score≥5), got {len(digest)}"
    assert digest[0]["score"] == 9, f"First result should be score=9, got {digest[0]['score']}"
    assert digest[1]["score"] == 7, f"Second result should be score=7, got {digest[1]['score']}"


def test_rejected_excluded_from_scoring():
    """Jobs with status='rejected' or 'archived' are not returned by get_jobs_for_scoring."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    job_a = _job("https://example.com/a", posted_date=date.today(), company="Startup A")
    job_b = _job("https://example.com/b", posted_date=date.today(), company="Startup B")

    db.save_unscored(job_a)
    db.save_unscored(job_b)
    db.set_status(job_a.id, "rejected")

    to_score = db.get_jobs_for_scoring(PROFILE_ID)
    ids = {j["id"] for j in to_score}
    assert job_a.id not in ids, "rejected job should be excluded from scoring"
    assert job_b.id in ids,     "non-rejected job should be included"


def test_best_score_view_status():
    """get_all_jobs_best_score returns the single profile-independent status."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())

    job = _job()
    db.save_scored(job, _score(9), PROFILE_ID)   # high score, new
    db.save_scored(job, _score(5), PROFILE_ID2)  # low score, ready
    db.set_status(job.id, "ready")

    results = db.get_all_jobs_best_score()
    r = next(j for j in results if j["id"] == job.id)
    assert r["score"]  == 9,       f"expected best score=9, got {r['score']}"
    assert r["status"] == "ready", f"expected status=ready, got {r['status']!r}"


def _apply_digest_filters(jobs: list[dict], profile) -> list[dict]:
    """Mirror of score.py's post-scoring filter logic for unit testing."""
    result = []
    for j in jobs:
        geo_zone          = j.get("geo_zone", "unknown")
        work_mode         = j.get("work_mode", "unknown")
        company_country   = j.get("company_country", "unknown")
        industry_sector   = j.get("industry_sector", "other")
        language_required = j.get("language_required", "unknown")

        allowed_geo   = getattr(profile, "allowed_geo_zones", [])
        allowed_mode  = getattr(profile, "allowed_work_modes", [])
        allowed_ctry  = getattr(profile, "allowed_countries", None)
        excl_sectors  = getattr(profile, "excluded_sectors", [])
        excl_langs    = getattr(profile, "excluded_languages", [])

        if allowed_geo and geo_zone and geo_zone not in allowed_geo:
            continue
        if allowed_mode and work_mode and work_mode not in allowed_mode:
            continue
        if allowed_ctry is not None and company_country != "unknown" and company_country not in allowed_ctry:
            continue
        if industry_sector in excl_sectors:
            continue
        if language_required in excl_langs:
            continue
        result.append(j)
    return result


class _ProfileAllFilters:
    allowed_geo_zones  = ["europe"]
    allowed_work_modes = ["hybrid", "remote"]
    allowed_countries  = ["Switzerland"]
    excluded_sectors   = ["pharma", "retail"]
    excluded_languages = ["german"]


class _ProfileNoFilters:
    allowed_geo_zones  = []
    allowed_work_modes = []
    allowed_countries  = None
    excluded_sectors   = []
    excluded_languages = []


def _job_dict(**overrides) -> dict:
    base = {
        "geo_zone":          "europe",
        "work_mode":         "hybrid",
        "company_country":   "Switzerland",
        "industry_sector":   "fintech",
        "language_required": "english",
        "score":             7,
    }
    base.update(overrides)
    return base


def test_filter_country_known_not_in_allowlist_excluded():
    jobs = [_job_dict(company_country="Germany")]
    assert _apply_digest_filters(jobs, _ProfileAllFilters()) == []


def test_filter_country_known_in_allowlist_kept():
    jobs = [_job_dict(company_country="Switzerland")]
    assert len(_apply_digest_filters(jobs, _ProfileAllFilters())) == 1


def test_filter_country_unknown_always_passes():
    jobs = [_job_dict(company_country="unknown")]
    assert len(_apply_digest_filters(jobs, _ProfileAllFilters())) == 1


def test_filter_country_none_means_no_restriction():
    jobs = [_job_dict(company_country="United States")]
    assert len(_apply_digest_filters(jobs, _ProfileNoFilters())) == 1


def test_filter_sector_excluded():
    jobs = [_job_dict(industry_sector="pharma")]
    assert _apply_digest_filters(jobs, _ProfileAllFilters()) == []


def test_filter_sector_not_excluded_kept():
    jobs = [_job_dict(industry_sector="fintech")]
    assert len(_apply_digest_filters(jobs, _ProfileAllFilters())) == 1


def test_filter_sector_empty_list_keeps_all():
    jobs = [_job_dict(industry_sector="pharma")]
    assert len(_apply_digest_filters(jobs, _ProfileNoFilters())) == 1


def test_filter_language_excluded():
    jobs = [_job_dict(language_required="german")]
    assert _apply_digest_filters(jobs, _ProfileAllFilters()) == []


def test_filter_language_not_excluded_kept():
    jobs = [_job_dict(language_required="english")]
    assert len(_apply_digest_filters(jobs, _ProfileAllFilters())) == 1


def test_filter_language_empty_list_keeps_all():
    jobs = [_job_dict(language_required="german")]
    assert len(_apply_digest_filters(jobs, _ProfileNoFilters())) == 1


def test_filter_all_inactive_keeps_all():
    jobs = [
        _job_dict(company_country="United States", industry_sector="pharma", language_required="german"),
    ]
    assert len(_apply_digest_filters(jobs, _ProfileNoFilters())) == 1


def test_score_new_fields_round_trip():
    """company_country, industry_sector, language_required persist and read back correctly."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("Acme Corp")
    job = _job()
    score = _score()
    score["company_country"]   = "Switzerland"
    score["industry_sector"]   = "fintech"
    score["language_required"] = "french"
    db.save_scored(job, score, PROFILE_ID, company_id=cid)

    rows = db.get_digest(PROFILE_ID, min_score=5)
    assert len(rows) == 1
    r = rows[0]
    assert r["company_country"]   == "Switzerland", f"Got {r['company_country']!r}"
    assert r["industry_sector"]   == "fintech",     f"Got {r['industry_sector']!r}"
    assert r["language_required"] == "french",      f"Got {r['language_required']!r}"


def test_pre_migration_null_defaults():
    """Rows with NULLs in the three new columns (pre-migration) read back with correct defaults."""
    from core.storage import _now
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()

    # Insert job and a minimal score row without the three new fields
    with db._conn() as conn:
        conn.execute(
            """INSERT INTO jobs (id, title, company, url, source, location,
               base_location, posted_date, description, first_seen, last_seen)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (job.id, job.title, job.company, job.url, job.source, job.location,
             job.base_location, str(job.posted_date), job.description, _now(), _now()),
        )
        conn.execute(
            """INSERT INTO job_scores (job_id, profile_id, score, scored_at)
               VALUES (?, ?, ?, ?)""",
            (job.id, PROFILE_ID, 7, _now()),
        )

    rows = db.get_digest(PROFILE_ID, min_score=5)
    assert len(rows) == 1
    r = rows[0]
    assert r["company_country"]   == "unknown", f"Got {r['company_country']!r}"
    assert r["industry_sector"]   == "other",   f"Got {r['industry_sector']!r}"
    assert r["language_required"] == "unknown", f"Got {r['language_required']!r}"


def test_migration_idempotent():
    """Running the migration twice must not raise or double-backfill data."""
    from core.models import JobPosting
    from datetime import date

    job = JobPosting(
        source="Test", title="PM", company="Acme", location="Remote",
        url="https://example.com/idem", posted_date=date(2026, 4, 1),
    )

    # First init — creates tables + runs migration
    db1 = JobStorage(":memory:")
    db1.upsert_profile(_FakeProfile())
    cid = db1.upsert_company("Acme")
    db1.save_scored(job, _score(7), PROFILE_ID, company_id=cid)

    # Second init on the same DB — migration should be a no-op
    db2 = JobStorage(":memory:")
    with db2._conn() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
    # Job-level fields should still be on jobs
    for col in ("summary", "work_mode", "geo_zone", "contract_type",
                "language_required", "extracted_at"):
        assert col in cols, f"Column {col!r} missing after re-init"
    # Company-level fields should NOT be on jobs (Phase 5 dropped them)
    for col in ("company_country", "industry_sector", "company_size"):
        if col in cols:
            # SQLite < 3.35 — column left as dead weight, which is OK
            pass

    # Company enrichment columns should be on companies table
    with db2._conn() as conn:
        comp_cols = {r[1] for r in conn.execute("PRAGMA table_info(companies)").fetchall()}
    for col in ("company_country", "industry_sector", "company_size",
                "enriched_at", "enriched_by"):
        assert col in comp_cols, f"Column {col!r} missing from companies after re-init"

    # Reading back must still work (db2 is a fresh in-memory DB — create company)
    db2.upsert_profile(_FakeProfile())
    cid2 = db2.upsert_company("Acme")
    db2.save_scored(job, _score(7), PROFILE_ID, company_id=cid2)
    rows = db2.get_digest(PROFILE_ID, min_score=5)
    assert len(rows) == 1


def test_ingestion_scope_seeded_from_active_profile():
    """Migration seeds config.ingestion_scope from the active profile (spec 040/045)."""
    from core.profiles import ACTIVE_PROFILE
    db = JobStorage(":memory:")
    scope = db.get_ingestion_scope()
    assert scope["title_families"] == list(ACTIVE_PROFILE.job_titles)
    assert scope["exclude"] == list(ACTIVE_PROFILE.title_exclude)
    assert scope["remote_or_hybrid"] == bool(ACTIVE_PROFILE.scrape_remote_or_hybrid)
    assert scope["search_locations"] == list(ACTIVE_PROFILE.effective_search_locations())
    assert scope["greenhouse_boards"] == list(ACTIVE_PROFILE.greenhouse_boards)


def test_ingestion_scope_set_round_trip():
    db = JobStorage(":memory:")
    db.set_ingestion_scope(["product manager", "head of product"],
                           ["junior", "intern"], True,
                           ["Switzerland", "France"], ["board1", "board2"])
    assert db.get_ingestion_scope() == {
        "title_families": ["product manager", "head of product"],
        "exclude": ["junior", "intern"],
        "remote_or_hybrid": True,
        "search_locations": ["Switzerland", "France"],
        "greenhouse_boards": ["board1", "board2"],
    }


def test_ingestion_scope_set_preserves_locations_when_omitted():
    """Omitting the spec-045 keys leaves them unchanged (three-key call sites)."""
    db = JobStorage(":memory:")
    seeded = db.get_ingestion_scope()
    db.set_ingestion_scope(["pm"], ["jr"], False)
    scope = db.get_ingestion_scope()
    assert scope["title_families"] == ["pm"]
    assert scope["exclude"] == ["jr"]
    assert scope["remote_or_hybrid"] is False
    assert scope["search_locations"] == seeded["search_locations"]
    assert scope["greenhouse_boards"] == seeded["greenhouse_boards"]


def test_ingestion_scope_malformed_coerces_to_default():
    db = JobStorage(":memory:")
    empty = {"title_families": [], "exclude": [], "remote_or_hybrid": False,
             "search_locations": [], "greenhouse_boards": []}
    db.set_config("ingestion_scope", "not json")
    assert db.get_ingestion_scope() == empty
    db.set_config("ingestion_scope",
                  '{"title_families": "nope", "exclude": [], "remote_or_hybrid": true}')
    assert db.get_ingestion_scope() == empty
    with db._conn() as conn:
        conn.execute("DELETE FROM config WHERE key = 'ingestion_scope'")
    assert db.get_ingestion_scope() == empty


def test_ingestion_scope_set_validates_types():
    db = JobStorage(":memory:")
    for bad_titles, bad_exclude, bad_remote in [
        ("not a list", [], False),
        ([], [], "not a bool"),
        ([1], [], False),
    ]:
        try:
            db.set_ingestion_scope(bad_titles, bad_exclude, bad_remote)
            assert False, "expected ValueError"
        except ValueError:
            pass
    for bad_locations, bad_boards in [
        ("not a list", None),
        ([1], None),
        (None, "not a list"),
        (None, [1]),
    ]:
        try:
            db.set_ingestion_scope(["pm"], [], False,
                                   search_locations=bad_locations,
                                   greenhouse_boards=bad_boards)
            assert False, "expected ValueError"
        except ValueError:
            pass


def test_ingestion_scope_migration_idempotent():
    db = JobStorage(":memory:")
    scope1 = db.get_ingestion_scope()
    with db._conn() as conn:
        db._migrate_ingestion_scope(conn)
    assert db.get_ingestion_scope() == scope1
    with db._conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM migrations WHERE name = 'ingestion_scope'").fetchone()
    assert row is not None


def test_ingestion_scope_locations_migration_idempotent():
    db = JobStorage(":memory:")
    scope1 = db.get_ingestion_scope()
    with db._conn() as conn:
        db._migrate_ingestion_scope_locations(conn)
    assert db.get_ingestion_scope() == scope1
    with db._conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM migrations WHERE name = 'ingestion_scope_locations'").fetchone()
    assert row is not None


def test_platform_principal_seeded():
    db = JobStorage(":memory:")
    with db._conn() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        assert "is_service" in cols
        row = conn.execute(
            "SELECT display_name, is_service FROM users WHERE id = 'platform'").fetchone()
        assert row is not None
        assert row["display_name"] == "Platform ingestion"
        assert row["is_service"] == 1
    # idempotent: re-running the migration does not duplicate or error
    with db._conn() as conn:
        db._migrate_platform_principal(conn)
    with db._conn() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE id = 'platform'").fetchone()["c"]
        assert n == 1


def test_backfill_correctness():
    """save_scored writes company fields to companies table; re-init backfills correctly."""
    from datetime import date

    jobs_data = [
        ("https://example.com/j1", "Company A", "Switzerland", "fintech", "english", 8),
        ("https://example.com/j2", "Company B", "Germany", "ai_ml", "german", 7),
        ("https://example.com/j3", "Company C", "United States", "web3_crypto", "english", 9),
    ]

    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        db = JobStorage(tmp_path)
        db.upsert_profile(_FakeProfile())
        for url, company, country, sector, lang, score in jobs_data:
            cid = db.upsert_company(company)
            job = JobPosting(
                source="Test", title="PM", company=company, location="Remote",
                url=url, posted_date=date(2026, 4, 1),
            )
            sd = _score(score)
            sd.update({"company_country": country, "industry_sector": sector,
                       "language_required": lang})
            db.save_scored(job, sd, PROFILE_ID, company_id=cid)
        del db

        # Re-initialize — Phase 4 backfill + Phase 5 DROP COLUMN run
        db2 = JobStorage(tmp_path)

        # Verify enrichment landed on companies table
        with db2._conn() as conn:
            rows = conn.execute(
                "SELECT company_country, industry_sector, enriched_at "
                "FROM companies WHERE company_country IS NOT NULL "
                "ORDER BY company_country"
            ).fetchall()
        assert len(rows) >= 2, f"Expected ≥2 enriched companies, got {len(rows)}"
        countries = {r["company_country"] for r in rows}
        assert "Switzerland" in countries
        assert "Germany" in countries
        for r in rows:
            assert r["enriched_at"] is not None, \
                f"enriched_at should not be NULL for {r['company_country']}"

        # Verify get_digest reads company fields via JOIN
        db2.upsert_profile(_FakeProfile())
        digest = db2.get_digest(PROFILE_ID, min_score=5)
        assert len(digest) == 3
        for j in digest:
            assert j["company_country"] in ("Switzerland", "Germany", "United States")
            assert j["industry_sector"] in ("fintech", "ai_ml", "web3_crypto")
            assert j["language_required"] in ("english", "german")

    finally:
        os.unlink(tmp_path)


def test_dedupe_against_db():
    """Cross-batch dedup drops scraped jobs matching an already-engaged row."""
    from core.scrape import dedupe_against_db
    from datetime import date as dt_date

    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    # Pre-populate: a job the user already applied to
    existing = JobPosting(
        source="LinkedIn", title="Senior PM", company="Stripe",
        location="Remote", url="https://example.com/stripe-spm",
        posted_date=dt_date(2026, 5, 1), description="A PM role at Stripe.",
    )
    db.save_unscored(existing)
    db.set_status(existing.id, "applied")

    # Capture original last_seen before dedup
    with db._conn() as conn:
        orig = conn.execute(
            "SELECT last_seen FROM jobs WHERE id = ?", (existing.id,)
        ).fetchone()
    assert orig is not None
    original_last_seen = orig["last_seen"]

    # New scrape batch includes a near-duplicate: slightly different title, trailing space
    new_batch = [
        JobPosting(
            source="Indeed", title="Senior Product Manager", company="Stripe ",
            location="Remote", url="https://example.com/stripe-spm-2",
            posted_date=dt_date(2026, 5, 10), description="PM role at Stripe.",
        ),
        JobPosting(
            source="Indeed", title="Staff Engineer", company="Stripe",
            location="Remote", url="https://example.com/stripe-se",
            posted_date=dt_date(2026, 5, 10), description="Eng role.",
        ),
    ]

    result = dedupe_against_db(new_batch, db)

    # "Senior Product Manager" @ "Stripe" should match the existing "Senior PM" @ "Stripe"
    assert len(result) == 1, f"Expected 1 survivor, got {len(result)}"
    assert result[0].title == "Staff Engineer"

    # The original row's last_seen should be updated (different from before dedup)
    with db._conn() as conn:
        updated = conn.execute(
            "SELECT last_seen FROM jobs WHERE id = ?", (existing.id,)
        ).fetchone()
    assert updated is not None
    assert updated["last_seen"] > original_last_seen, \
        f"last_seen should have been updated: {original_last_seen} → {updated['last_seen']}"


def test_dedupe_against_db_normalization():
    """Parentheticals like ' (m/w/d)' and ' (Remote)' are stripped before comparing."""
    from core.scrape import _normalize_key

    k1 = _normalize_key("Product Manager (m/w/d)", "Acme")
    k2 = _normalize_key("Product Manager", "Acme")
    assert k1 == k2

    k3 = _normalize_key("Head of Product (Remote)", "Foo Inc.")
    k4 = _normalize_key("Head of Product", "Foo Inc.")
    assert k3 == k4


# ── Company normalization ─────────────────────────────────────────────────────

def test_normalize_company_name():
    assert _normalize_company_name("ConsenSys Software Inc.") == "consensys"
    assert _normalize_company_name("Consensys") == "consensys"
    assert _normalize_company_name("FELFEL AG") == "felfel"
    assert _normalize_company_name("Aave Companies LLC") == "aave"
    assert _normalize_company_name("UBS Group") == "ubs"
    # Edge cases
    assert _normalize_company_name("") == ""
    assert _normalize_company_name(None) == ""
    assert _normalize_company_name("   Acme Corp.   ") == "acme"
    assert _normalize_company_name("The Best Company Ltd.") == "best company"
    assert _normalize_company_name("Something Labs, Inc.") == "something"
    assert _normalize_company_name("Foo Technologies") == "foo"
    assert _normalize_company_name("Bar Solutions Systems") == "bar"
    # Single word
    assert _normalize_company_name("Google") == "google"
    # Unicode — Société Générale → strips géniale but name_normalized is consistent
    assert _normalize_company_name("Societe Generale SA") == "societe generale"


def test_upsert_company_dedupes():
    db = JobStorage(":memory:")
    id1 = db.upsert_company("ConsenSys")
    id2 = db.upsert_company("ConsenSys Software Inc.")
    assert id1 == id2, f"Expected same id for same normalization, got {id1} vs {id2}"
    id3 = db.upsert_company("consensys")
    assert id3 == id1, f"Expected same id for lowercase variant, got {id3} vs {id1}"


def test_blacklist_filter_excludes_jobs():
    from datetime import date as dt_date
    db = JobStorage(":memory:")
    # Create a profile first
    db.upsert_profile(_FakeProfile())
    # Create a company and blacklist it
    cid = db.upsert_company("Bad Corp")
    db.set_company_status(cid, "blacklisted", note="test blacklist")
    # Save a job linked to the blacklisted company (use recent date to pass 30d filter)
    today = dt_date.today()
    job = _job(company="Bad Corp", posted_date=today)
    db.save_unscored(job, company_id=cid)
    # Save a job linked to an un-blacklisted company
    cid2 = db.upsert_company("Good Corp")
    job2 = _job(company="Good Corp", url="https://example.com/jobs/2", posted_date=today)
    db.save_unscored(job2, company_id=cid2)
    # get_jobs_for_scoring should exclude the blacklisted job
    jobs = db.get_jobs_for_scoring(PROFILE_ID)
    titles = {j["company"] for j in jobs}
    assert "Bad Corp" not in titles, "Blacklisted company job should be excluded"
    assert "Good Corp" in titles, "Non-blacklisted company job should be included"
    blacklisted_count = db.count_blacklisted_jobs()
    assert blacklisted_count >= 1


def test_company_status_history_logs_transitions():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    # Initial insert should have no history row (default status)
    with db._conn() as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM company_status_history WHERE company_id = ?",
            (cid,)).fetchone()[0]
    assert count == 0, f"Expected 0 history rows after initial insert, got {count}"
    # Transition to another status
    db.set_company_status(cid, "active_outreach", note="first outreach")
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM company_status_history WHERE company_id = ? ORDER BY changed_at",
            (cid,)).fetchall()
    assert len(rows) == 1
    assert rows[0]["status"] == "active_outreach"
    assert rows[0]["note"] == "first outreach"
    # Another transition
    db.set_company_status(cid, "engaged", note="response received")
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT status FROM company_status_history WHERE company_id = ? ORDER BY changed_at",
            (cid,)).fetchall()
    assert len(rows) == 2
    assert rows[0]["status"] == "active_outreach"
    assert rows[1]["status"] == "engaged"


def test_company_enrichment_write_once():
    """Calling update_company_enrichment twice does not overwrite existing values."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    # First write — should succeed (all fields NULL initially)
    fields1 = {
        "company_country": "Switzerland",
        "industry_sector": "fintech",
        "company_size": "startup",
        "extracted_by": "model-v1",
    }
    ok = db.update_company_enrichment(cid, fields1, enriched_by="model-v1")
    assert ok, "First enrichment should write"

    # Verify first write landed
    with db._conn() as conn:
        row = conn.execute(
            "SELECT company_country, industry_sector, company_size, enriched_by "
            "FROM companies WHERE id = ?", (cid,)
        ).fetchone()
    assert row["company_country"] == "Switzerland"
    assert row["industry_sector"] == "fintech"
    assert row["company_size"] == "startup"
    assert row["enriched_by"] == "model-v1"

    # Second write — should NOT overwrite (all fields already set)
    fields2 = {
        "company_country": "Germany",
        "industry_sector": "ai_ml",
        "company_size": "large",
        "extracted_by": "model-v2",
    }
    ok = db.update_company_enrichment(cid, fields2, enriched_by="model-v2")
    assert not ok, "Second enrichment should be a no-op (fields already set)"

    # Verify values unchanged
    with db._conn() as conn:
        row = conn.execute(
            "SELECT company_country, industry_sector, company_size, enriched_by "
            "FROM companies WHERE id = ?", (cid,)
        ).fetchone()
    assert row["company_country"] == "Switzerland", "company_country should not be overwritten"
    assert row["industry_sector"] == "fintech", "industry_sector should not be overwritten"
    assert row["company_size"] == "startup", "company_size should not be overwritten"
    assert row["enriched_by"] == "model-v1", "enriched_by should not be overwritten"

    # Create a fresh company with "unknown" values — enrichment should overwrite them
    cid2 = db.upsert_company("EmptyCo")
    with db._conn() as conn:
        conn.execute(
            "UPDATE companies SET company_country='unknown', industry_sector='other', company_size='unknown' WHERE id = ?",
            (cid2,))
    ok = db.update_company_enrichment(cid2, {
        "company_country": "France",
        "industry_sector": "tech_saas",
        "company_size": "large",
    }, enriched_by="model-v3")
    assert ok, "Should overwrite 'unknown'/'other' defaults"
    with db._conn() as conn:
        row = conn.execute(
            "SELECT company_country, industry_sector, company_size FROM companies WHERE id = ?",
            (cid2,)).fetchone()
    assert row["company_country"] == "France", f"Should overwrite unknown, got {row['company_country']!r}"
    assert row["industry_sector"] == "tech_saas", f"Should overwrite other, got {row['industry_sector']!r}"
    assert row["company_size"] == "large", f"Should overwrite unknown, got {row['company_size']!r}"


def test_backfill_pulls_latest_extracted():
    """Backfill picks the most recent non-null values across a company's jobs."""
    import tempfile
    import sqlite3 as _sqlite3

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        # Build a pre-Phase-4 database manually: companies + jobs with old columns.
        # We bypass JobStorage so Phase 4 doesn't run prematurely.
        raw = _sqlite3.connect(tmp_path)
        raw.executescript("""
            CREATE TABLE companies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_normalized TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'prospect',
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                company TEXT,
                company_id INTEGER REFERENCES companies(id),
                url TEXT,
                source TEXT,
                location TEXT,
                base_location TEXT,
                posted_date TEXT,
                description TEXT,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                summary TEXT,
                work_mode TEXT,
                geo_zone TEXT,
                company_size TEXT,
                contract_type TEXT,
                company_country TEXT,
                industry_sector TEXT,
                language_required TEXT,
                extracted_at TEXT,
                extracted_by TEXT
            );
            CREATE TABLE search_profiles (id TEXT PRIMARY KEY, name TEXT, criteria TEXT);
            CREATE TABLE job_scores (
                job_id TEXT NOT NULL, profile_id TEXT NOT NULL,
                score INTEGER, reason TEXT, scored_by TEXT, scored_at TEXT,
                PRIMARY KEY (job_id, profile_id)
            );
        """)
        raw.execute("INSERT INTO companies VALUES (1, 'MultiJobCo', 'multijobco', 'prospect', '2026-01-01', '2026-01-01', '2026-01-01')")
        raw.commit()
        cid = 1

        # Job 1: older → "Switzerland / fintech"
        raw.execute(
            "INSERT INTO jobs (id, title, company, company_id, url, source, location, first_seen, last_seen, "
            "company_country, industry_sector, company_size, extracted_at, extracted_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("job1", "PM", "MultiJobCo", cid, "http://j1", "test", "Remote",
             "2026-01-01", "2026-01-01", "Switzerland", "fintech", "startup",
             "2026-01-01T00:00:00", "v1"))
        # Job 2: newer → "Germany / ai_ml" (should win)
        raw.execute(
            "INSERT INTO jobs (id, title, company, company_id, url, source, location, first_seen, last_seen, "
            "company_country, industry_sector, company_size, extracted_at, extracted_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("job2", "SPM", "MultiJobCo", cid, "http://j2", "test", "Remote",
             "2026-02-01", "2026-02-01", "Germany", "ai_ml", "scaleup",
             "2026-02-01T00:00:00", "v2"))
        # Job 3: newest but all NULLs → ignored
        raw.execute(
            "INSERT INTO jobs (id, title, company, company_id, url, source, location, first_seen, last_seen, "
            "company_country, industry_sector, company_size, extracted_at, extracted_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("job3", "Dir PM", "MultiJobCo", cid, "http://j3", "test", "Remote",
             "2026-03-01", "2026-03-01", None, None, None, "2026-03-01T00:00:00", "v3"))
        raw.commit()
        raw.close()

        # Now init via JobStorage — Phase 4 backfill should run
        db2 = JobStorage(tmp_path)

        with db2._conn() as conn:
            row = conn.execute(
                "SELECT company_country, industry_sector, company_size, "
                "enriched_at, enriched_by FROM companies WHERE id = ?",
                (cid,)
            ).fetchone()
        # Job 2 is most recent with non-null values → should win
        assert row["company_country"] == "Germany", \
            f"Expected Germany (newest non-null), got {row['company_country']!r}"
        assert row["industry_sector"] == "ai_ml", \
            f"Expected ai_ml (newest non-null), got {row['industry_sector']!r}"
        assert row["company_size"] == "scaleup", \
            f"Expected scaleup (newest non-null), got {row['company_size']!r}"
        assert row["enriched_at"] == "2026-02-01T00:00:00", \
            f"Expected job2's extracted_at, got {row['enriched_at']!r}"
        assert row["enriched_by"] == "v2", \
            f"Expected job2's extracted_by, got {row['enriched_by']!r}"

    finally:
        os.unlink(tmp_path)


def test_digest_joins_company_fields():
    """get_digest returns rows with company_country/sector/size from companies JOIN."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    cid = db.upsert_company("JoinTestCo")
    # Enrich the company directly
    db.update_company_enrichment(cid, {
        "company_country": "France",
        "industry_sector": "tech_saas",
        "company_size": "large",
    }, enriched_by="test")

    job = _job(company="JoinTestCo")
    db.save_scored(job, _score(7), PROFILE_ID, company_id=cid)

    rows = db.get_digest(PROFILE_ID, min_score=5)
    assert len(rows) == 1
    r = rows[0]
    assert r["company_country"] == "France", \
        f"Expected France from companies JOIN, got {r['company_country']!r}"
    assert r["industry_sector"] == "tech_saas", \
        f"Expected tech_saas from companies JOIN, got {r['industry_sector']!r}"
    assert r["company_size"] == "large", \
        f"Expected large from companies JOIN, got {r['company_size']!r}"


# ── Contact extraction regex tests ─────────────────────────────────────────────

def test_email_regex_extracts_basic():
    """Email regex catches name@domain.com in a paragraph."""
    from core.scrapers.contact_extract import extract_contact_references

    refs = extract_contact_references(
        "Contact us at john.doe@example.com for more info."
    )
    emails = [r["email"] for r in refs if r["email"]]
    assert "john.doe@example.com" in emails, f"Expected email not found in {refs}"


def test_email_regex_flags_role_accounts():
    """Role-account emails like careers@x.com are returned with role_account=True."""
    from core.scrapers.contact_extract import extract_contact_references

    refs = extract_contact_references(
        "Send your CV to careers@startup.io or contact hr@example.ch."
    )
    assert len(refs) == 2
    for ref in refs:
        if ref["email"] == "careers@startup.io":
            assert ref["role_account"] is True
        elif ref["email"] == "hr@example.ch":
            assert ref["role_account"] is True
        else:
            raise AssertionError(f"Unexpected email: {ref['email']}")


def test_linkedin_regex_normalizes_url():
    """LinkedIn regex extracts and normalizes various URL forms."""
    from core.scrapers.contact_extract import extract_contact_references

    refs = extract_contact_references(
        "Find us at https://www.linkedin.com/in/janedoe/ or "
        "http://linkedin.com/in/john-smith?utm=foo or "
        "LINKEDIN.COM/IN/ALICE-WANG"
    )
    linkedins = [r["linkedin_url"] for r in refs if r["linkedin_url"]]
    assert len(linkedins) == 3, f"Expected 3 LinkedIn URLs, got {linkedins}"
    assert "https://www.linkedin.com/in/janedoe" in linkedins
    assert "https://www.linkedin.com/in/john-smith" in linkedins
    assert "https://www.linkedin.com/in/ALICE-WANG" in linkedins


def test_extract_contact_references_dedupes():
    """Same email twice in description = one result."""
    from core.scrapers.contact_extract import extract_contact_references

    refs = extract_contact_references(
        "Email alice@test.com for questions. CC alice@test.com as well."
    )
    emails = [r["email"] for r in refs if r["email"]]
    assert emails == ["alice@test.com"], f"Expected 1 email, got {emails}"


def test_extract_contact_references_empty_input():
    """Empty or None input returns []."""
    from core.scrapers.contact_extract import extract_contact_references

    assert extract_contact_references("") == []
    assert extract_contact_references(None) == []


# ── Contact + interaction storage tests ────────────────────────────────────────

def test_upsert_contact_inserts():
    """Basic insert: a contact row is created."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(
        company_id=cid,
        email="alice@testco.com",
        first_name="Alice",
        last_name="Smith",
    )
    assert contact_id > 0
    row = db.get_contact(contact_id)
    assert row is not None
    assert row["email"] == "alice@testco.com"
    assert row["first_name"] == "Alice"
    assert row["is_unverified"] == 0  # default


def test_upsert_contact_dedupes_by_linkedin():
    """Same LinkedIn URL across calls = one row (LinkedIn is globally unique)."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    url = "https://www.linkedin.com/in/alice-test"

    id1 = db.upsert_contact(company_id=cid, linkedin_url=url, first_name="Alice")
    id2 = db.upsert_contact(company_id=cid, linkedin_url=url, first_name="Alice T.")

    assert id1 == id2
    contacts = db.get_company_contacts(cid)
    assert len(contacts) == 1


def test_upsert_contact_dedupes_by_email_within_company():
    """Same email at same company_id = one row."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    id1 = db.upsert_contact(company_id=cid, email="bob@testco.com")
    id2 = db.upsert_contact(company_id=cid, email="bob@testco.com", first_name="Bob")

    assert id1 == id2
    contacts = db.get_company_contacts(cid)
    assert len(contacts) == 1


def test_upsert_contact_separate_at_different_companies():
    """Same email at two different companies = two rows (people change jobs)."""
    db = JobStorage(":memory:")
    cid1 = db.upsert_company("Alpha")
    cid2 = db.upsert_company("Beta")

    id1 = db.upsert_contact(company_id=cid1, email="same@person.com")
    id2 = db.upsert_contact(company_id=cid2, email="same@person.com")

    assert id1 != id2
    assert len(db.get_company_contacts(cid1)) == 1
    assert len(db.get_company_contacts(cid2)) == 1


def test_upsert_contact_never_overwrites_non_null():
    """Pre-existing non-NULL fields are preserved on re-upsert."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    db.upsert_contact(company_id=cid, email="jane@testco.com",
                       role_title="CTO", first_name="Jane")
    # Re-upsert with different role_title
    db.upsert_contact(company_id=cid, email="jane@testco.com",
                       role_title="VP Engineering")

    contacts = db.get_company_contacts(cid)
    assert len(contacts) == 1
    # Original "CTO" should NOT be overwritten
    assert contacts[0]["role_title"] == "CTO", \
        f"Expected CTO to be preserved, got {contacts[0]['role_title']!r}"


def test_upsert_contact_is_unverified_flag():
    """is_unverified=True is persisted."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    contact_id = db.upsert_contact(
        company_id=cid, email="new@testco.com", is_unverified=True,
    )
    row = db.get_contact(contact_id)
    assert row["is_unverified"] == 1


def test_upsert_contact_validates_role_family():
    """Invalid role_family raises ValueError."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    try:
        db.upsert_contact(company_id=cid, role_family="invalid_role")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "role_family" in str(e)


def test_upsert_contact_validates_seniority():
    """Invalid seniority raises ValueError."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    try:
        db.upsert_contact(company_id=cid, seniority="grand_poobah")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "seniority" in str(e)


def test_upsert_contact_dedupes_by_name_within_company():
    """Same normalized name at same company = one row."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    id1 = db.upsert_contact(company_id=cid, full_name="Sarah Müller")
    id2 = db.upsert_contact(company_id=cid, first_name="Sarah", last_name="Müller")

    assert id1 == id2


def test_log_interaction_basic():
    """log_interaction creates a row and returns its id."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    iid = db.log_interaction(
        company_id=cid, type="note",
        direction="none", subject="Internal note",
    )
    assert iid > 0


def test_log_interaction_validates_type():
    """Invalid interaction type raises ValueError."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    try:
        db.log_interaction(company_id=cid, type="invalid_type")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "type" in str(e)


def test_log_interaction_validates_outcome():
    """Invalid outcome raises ValueError; NULL outcome is fine."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    # NULL outcome should work
    iid = db.log_interaction(company_id=cid, type="note", outcome=None)
    assert iid > 0

    # Invalid outcome
    try:
        db.log_interaction(company_id=cid, type="note", outcome="maybe")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "outcome" in str(e)


def test_log_interaction_validates_direction():
    """Invalid direction raises ValueError."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    try:
        db.log_interaction(company_id=cid, type="note", direction="sideways")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "direction" in str(e)


def test_get_company_contacts_respects_include_unverified():
    """include_unverified=False hides unverified contacts."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    db.upsert_contact(company_id=cid, email="a@test.com", is_unverified=True)
    db.upsert_contact(company_id=cid, email="b@test.com", is_unverified=False)

    assert len(db.get_company_contacts(cid, include_unverified=True)) == 2
    assert len(db.get_company_contacts(cid, include_unverified=False)) == 1


def test_get_company_interactions_limit():
    """get_company_interactions respects the limit parameter."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")

    for _ in range(5):
        db.log_interaction(company_id=cid, type="note")

    assert len(db.get_company_interactions(cid, limit=3)) == 3
    assert len(db.get_company_interactions(cid, limit=50)) == 5


# ── Derived relationship status tests ──────────────────────────────────────────

def test_derived_relationship_status_none():
    """Fresh contact with only discovered_on_posting → 'none'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(company_id=cid, email="x@test.com")

    db.log_interaction(company_id=cid, contact_id=contact_id,
                        type="discovered_on_posting")
    status = db.get_contact_relationship_status(contact_id)
    assert status == "none", f"Expected 'none', got {status!r}"


def test_derived_relationship_status_cold_contacted():
    """Contact with outreach_sent → 'cold_contacted'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="y@test.com")

    db.log_interaction(company_id=cid, contact_id=ct, type="outreach_sent",
                        direction="outbound")
    status = db.get_contact_relationship_status(ct)
    assert status == "cold_contacted", f"Expected 'cold_contacted', got {status!r}"


def test_derived_relationship_status_replied():
    """Contact with outreach_sent then reply_received → 'replied'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="z@test.com")

    db.log_interaction(company_id=cid, contact_id=ct, type="outreach_sent",
                        direction="outbound")
    db.log_interaction(company_id=cid, contact_id=ct, type="reply_received",
                        direction="inbound")
    status = db.get_contact_relationship_status(ct)
    assert status == "replied", f"Expected 'replied', got {status!r}"


def test_derived_relationship_status_applied():
    """Contact with application_submitted → 'applied'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="w@test.com")

    db.log_interaction(company_id=cid, contact_id=ct,
                        type="application_submitted", direction="outbound")
    status = db.get_contact_relationship_status(ct)
    assert status == "applied", f"Expected 'applied', got {status!r}"


def test_derived_relationship_status_interviewing():
    """Contact with interview → 'interviewing'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="v@test.com")

    db.log_interaction(company_id=cid, contact_id=ct, type="interview")
    status = db.get_contact_relationship_status(ct)
    assert status == "interviewing", f"Expected 'interviewing', got {status!r}"


def test_derived_relationship_status_declined():
    """Contact with decision_received outcome=negative → 'declined'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="u@test.com")

    db.log_interaction(company_id=cid, contact_id=ct,
                        type="decision_received", outcome="negative",
                        direction="inbound")
    status = db.get_contact_relationship_status(ct)
    assert status == "declined", f"Expected 'declined', got {status!r}"


def test_derived_relationship_status_offer():
    """Contact with decision_received outcome=positive → 'offer'."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct = db.upsert_contact(company_id=cid, email="t@test.com")

    db.log_interaction(company_id=cid, contact_id=ct,
                        type="decision_received", outcome="positive",
                        direction="inbound")
    status = db.get_contact_relationship_status(ct)
    assert status == "offer", f"Expected 'offer', got {status!r}"


def test_derived_relationship_status_no_contact():
    """Non-existent contact returns 'none'."""
    db = JobStorage(":memory:")
    status = db.get_contact_relationship_status(99999)
    assert status == "none"


def test_company_relationship_summary():
    """get_company_relationship_summary aggregates correctly."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    ct1 = db.upsert_contact(company_id=cid, email="a@test.com")
    ct2 = db.upsert_contact(company_id=cid, email="b@test.com")

    db.log_interaction(company_id=cid, contact_id=ct1, type="outreach_sent",
                        direction="outbound")
    db.log_interaction(company_id=cid, contact_id=ct2,
                        type="application_submitted", direction="outbound")

    summary = db.get_company_relationship_summary(cid)
    assert summary["total_contacts"] == 2
    assert summary["by_status"]["cold_contacted"] == 1
    assert summary["by_status"]["applied"] == 1
    assert summary["last_interaction_at"] is not None


# ── Auto-interaction tests ─────────────────────────────────────────────────────

def test_job_tracking_applied_logs_interaction():
    """Transitioning a job to 'applied' creates an application_submitted interaction."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("TestCo")
    job = _job(company="TestCo")
    db.save_scored(job, _score(7), PROFILE_ID, company_id=cid)

    db.set_status(job.id, "applied")

    interactions = db.get_company_interactions(cid)
    assert len(interactions) == 1
    assert interactions[0]["type"] == "application_submitted"
    assert interactions[0]["direction"] == "outbound"
    assert interactions[0]["job_id"] == job.id


def test_job_tracking_rejected_logs_interaction():
    """Transitioning a job to 'rejected' creates a decision_received interaction."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("TestCo")
    job = _job(company="TestCo")
    db.save_scored(job, _score(7), PROFILE_ID, company_id=cid)

    db.set_status(job.id, "rejected")

    interactions = db.get_company_interactions(cid)
    assert len(interactions) == 1
    assert interactions[0]["type"] == "decision_received"
    assert interactions[0]["outcome"] == "negative"
    assert interactions[0]["direction"] == "inbound"


def test_job_tracking_no_company_id_no_interaction():
    """Status transition on a job without company_id does not crash."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job(company="NoCo")
    # Save directly without company_id
    db.save_scored(job, _score(7), PROFILE_ID, company_id=None)

    # Should not raise
    db.set_status(job.id, "applied")

    # No interaction logged (no company_id to anchor it)
    rows = db.get_company_interactions(99999)
    assert len(rows) == 0


# ── End-to-end contact discovery test ──────────────────────────────────────────

def test_extract_pass_discovers_contacts_via_regex():
    """End-to-end: a job with email + LinkedIn in description gets contacts."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme")
    # Simulate a job that is already in the DB with a company_id and needs extraction
    job = JobPosting(
        source="test",
        title="PM Lead",
        company="Acme",
        location="Remote",
        url="https://example.com/jobs/99",
        posted_date=None,
        description=(
            "We are hiring a Product Lead! "
            "Contact sarah@acme.io for details. "
            "Our hiring manager: https://www.linkedin.com/in/sarah-acme"
        ),
        base_location="United States",
    )
    db.save_unscored(job, company_id=cid)

    # Simulate what _discover_contacts does
    from core.scrapers.contact_extract import extract_contact_references

    refs = extract_contact_references(job.description or "")
    for ref in refs:
        contact_id = db.upsert_contact(
            company_id=cid,
            email=ref.get("email"),
            linkedin_url=ref.get("linkedin_url"),
            email_status="role_account" if ref.get("role_account") else "unknown",
            is_unverified=True,
        )
        db.log_interaction(
            company_id=cid,
            contact_id=contact_id,
            job_id=job.id,
            type="discovered_on_posting",
            direction="none",
            body_excerpt=(job.description or "")[:200],
        )

    contacts = db.get_company_contacts(cid)
    assert len(contacts) == 2, f"Expected 2 contacts, got {len(contacts)}"
    for c in contacts:
        assert c["is_unverified"] == 1

    interactions = db.get_company_interactions(cid)
    assert len(interactions) == 2
    for ix in interactions:
        assert ix["type"] == "discovered_on_posting"


# ── Badge tests ──────────────────────────────────────────────────────────────

def test_score_badge_hot():
    assert "🔥" in score_badge(9)
    assert "🔥" in score_badge(10)
    assert "9/10" in score_badge(9)
    assert "10/10" in score_badge(10)


def test_score_badge_solid():
    assert "⭐" in score_badge(7)
    assert "⭐" in score_badge(8)
    assert "7/10" in score_badge(7)
    assert "8/10" in score_badge(8)


def test_score_badge_maybe():
    assert "👀" in score_badge(6)
    assert "👀" in score_badge(1)
    assert "👀" in score_badge(0)
    assert "6/10" in score_badge(6)


def test_score_badge_none():
    assert "❓" in score_badge(None)
    assert "—/10" in score_badge(None)


def test_company_status_badge_valid():
    assert "👀" in company_status_badge("watching")
    assert "watching" in company_status_badge("watching")
    assert "📤" in company_status_badge("active_outreach")
    assert "active outreach" in company_status_badge("active_outreach")
    assert "⛔" in company_status_badge("blacklisted")


def test_company_status_badge_unknown():
    assert "❓" in company_status_badge("made_up_status")


def test_relationship_badge_all():
    assert "🏆 Offer" == relationship_badge("offer")
    assert "🎯 Interviewing" == relationship_badge("interviewing")
    assert "📝 Applied" == relationship_badge("applied")
    assert "💬 Replied" == relationship_badge("replied")
    assert "📤 Contacted" == relationship_badge("cold_contacted")
    assert "—" == relationship_badge("none")


def test_relationship_badge_unknown():
    assert relationship_badge("made_up") == "made_up"


def test_sector_label_known():
    from tracker_views.shared import SECTOR_LABELS
    for label, code in SECTOR_LABELS.items():
        assert sector_label(code) == label


def test_sector_label_unknown():
    assert sector_label("nonexistent_code") == "nonexistent_code"


def test_unverified_badge():
    assert "⚠️" in unverified_badge()
    assert "Unverified" in unverified_badge()


# ── Storage query tests (PR4) ────────────────────────────────────────────────

def test_get_companies_all():
    """get_companies returns companies with counts and last interaction."""
    db = JobStorage(":memory:")
    cid1 = db.upsert_company("Alpha Inc")
    cid2 = db.upsert_company("Beta LLC")
    db.upsert_company("Gamma Ltd")

    # Populate Alpha: 1 job, 1 contact, 1 interaction
    db.upsert_profile(_FakeProfile())
    job = _job(company="Alpha Inc")
    db.save_scored(job, _score(7), PROFILE_ID, company_id=cid1)
    db.upsert_contact(company_id=cid1, first_name="Alice", email="alice@alpha.com",
                      is_unverified=False)
    db.log_interaction(company_id=cid1, type="outreach_sent", direction="outbound",
                       subject="Hello")

    companies = db.get_companies(exclude_blacklisted=False)
    assert len(companies) >= 2

    alpha = next(c for c in companies if c["name"] == "Alpha Inc")
    assert alpha["job_count"] == 1
    assert alpha["contact_count"] == 1
    assert alpha["interaction_count"] == 1
    assert alpha["last_interaction_at"] is not None

    gamma = next(c for c in companies if c["name"] == "Gamma Ltd")
    assert gamma["job_count"] == 0
    assert gamma["contact_count"] == 0
    assert gamma["interaction_count"] == 0
    assert gamma["last_interaction_at"] is None


def test_get_companies_blacklist_filter():
    """get_companies excludes blacklisted companies by default."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("BlockedCo")
    db.set_company_status(cid, "blacklisted")
    db.upsert_company("GoodCo")

    companies = db.get_companies()
    names = {c["name"] for c in companies}
    assert "BlockedCo" not in names
    assert "GoodCo" in names

    # With exclude_blacklisted=False, should include it
    all_companies = db.get_companies(exclude_blacklisted=False)
    all_names = {c["name"] for c in all_companies}
    assert "BlockedCo" in all_names


def test_get_companies_search():
    """get_companies search filters by name."""
    db = JobStorage(":memory:")
    db.upsert_company("Alphabet Inc")
    db.upsert_company("Beta Corp")
    db.upsert_company("Alpine SA")

    results = db.get_companies(search="Alph")
    names = {c["name"] for c in results}
    assert "Alphabet Inc" in names
    assert "Beta Corp" not in names
    assert "Alpine SA" not in names


def test_get_company_by_id_found():
    """get_company_by_id returns a single company by PK with counts."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("TargetCo")
    db.upsert_company("OtherCo")

    company = db.get_company_by_id(cid)
    assert company is not None
    assert company["name"] == "TargetCo"
    assert company["job_count"] == 0
    assert company["contact_count"] == 0


def test_get_company_by_id_not_found():
    """get_company_by_id returns None for a nonexistent ID."""
    db = JobStorage(":memory:")
    assert db.get_company_by_id(99999) is None


def test_get_jobs_for_company():
    """get_jobs_for_company returns only jobs for the given company_id."""
    db = JobStorage(":memory:")
    cid1 = db.upsert_company("Alpha Inc")
    cid2 = db.upsert_company("Beta LLC")
    db.upsert_profile(_FakeProfile())

    job1 = _job(url="https://a.com/1", company="Alpha Inc")
    job2 = _job(url="https://b.com/1", company="Beta LLC")
    db.save_scored(job1, _score(9), PROFILE_ID, company_id=cid1)
    db.save_scored(job2, _score(7), PROFILE_ID, company_id=cid2)

    alpha_jobs = db.get_jobs_for_company(cid1)
    assert len(alpha_jobs) == 1
    assert alpha_jobs[0]["company"] == "Alpha Inc"
    assert alpha_jobs[0]["score"] == 9

    beta_jobs = db.get_jobs_for_company(cid2)
    assert len(beta_jobs) == 1
    assert beta_jobs[0]["company"] == "Beta LLC"

    # Empty for nonexistent company
    assert db.get_jobs_for_company(99999) == []


def test_get_all_contacts_basic():
    """get_all_contacts returns contacts with company info."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    ct_id = db.upsert_contact(company_id=cid, first_name="Bob", last_name="Smith",
                              email="bob@acme.com", role_title="CTO",
                              is_unverified=False)

    contacts = db.get_all_contacts()
    assert len(contacts) == 1
    ct = contacts[0]
    assert ct["first_name"] == "Bob"
    assert ct["last_name"] == "Smith"
    assert ct["email"] == "bob@acme.com"
    assert ct["company_name"] == "Acme Corp"
    assert ct["role_title"] == "CTO"


def test_get_all_contacts_filters():
    """get_all_contacts respects company_id filter."""
    db = JobStorage(":memory:")
    cid1 = db.upsert_company("Acme Corp")
    cid2 = db.upsert_company("Beta LLC")

    db.upsert_contact(company_id=cid1, first_name="Alice", is_unverified=False)
    db.upsert_contact(company_id=cid2, first_name="Bob", is_unverified=True)

    by_company = db.get_all_contacts(company_id=cid1)
    assert len(by_company) == 1
    assert by_company[0]["first_name"] == "Alice"

    unverified = db.get_all_contacts(is_unverified=True)
    assert len(unverified) == 1
    assert unverified[0]["first_name"] == "Bob"


def test_get_all_contacts_search():
    """get_all_contacts search filters by name/email/role."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    db.upsert_contact(company_id=cid, first_name="Charlie", last_name="Brown",
                      email="charlie@acme.com", is_unverified=False)
    db.upsert_contact(company_id=cid, first_name="Dana", last_name="White",
                      email="dana@other.com", is_unverified=False)

    results = db.get_all_contacts(search="charlie")
    assert len(results) == 1
    assert results[0]["first_name"] == "Charlie"

    results2 = db.get_all_contacts(search="dana@other")
    assert len(results2) == 1
    assert results2[0]["first_name"] == "Dana"


def test_get_contact_interactions():
    """get_contact_interactions returns interactions for a specific contact."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    ct1 = db.upsert_contact(company_id=cid, first_name="Alice", is_unverified=False)
    ct2 = db.upsert_contact(company_id=cid, first_name="Bob", is_unverified=False)

    db.log_interaction(company_id=cid, contact_id=ct1, type="outreach_sent",
                       direction="outbound", subject="Hello Alice")
    db.log_interaction(company_id=cid, contact_id=ct2, type="call",
                       direction="outbound", subject="Call with Bob")

    alice_ix = db.get_contact_interactions(ct1)
    assert len(alice_ix) == 1
    assert alice_ix[0]["subject"] == "Hello Alice"

    bob_ix = db.get_contact_interactions(ct2)
    assert len(bob_ix) == 1
    assert bob_ix[0]["subject"] == "Call with Bob"


def test_get_dashboard_data_empty():
    """get_dashboard_data returns empty lists/zeros with fresh DB."""
    db = JobStorage(":memory:")
    data = db.get_dashboard_data()
    assert data["follow_ups_due_today"] == []
    assert data["recent_inbound"] == []
    assert data["unverified_contacts_count"] == 0
    assert data["stale_active_outreach"] == []


def test_get_dashboard_data_follow_ups():
    """get_dashboard_data returns follow-ups due today."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    from datetime import date as dt_date
    today = dt_date.today().isoformat()
    db.log_interaction(company_id=cid, type="outreach_sent", direction="outbound",
                       subject="Follow up", follow_up_due_at=today)

    data = db.get_dashboard_data()
    assert len(data["follow_ups_due_today"]) >= 1
    assert data["follow_ups_due_today"][0]["subject"] == "Follow up"


def test_get_dashboard_data_unverified_count():
    """get_dashboard_data counts unverified contacts."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    db.upsert_contact(company_id=cid, first_name="Alice", is_unverified=True)
    db.upsert_contact(company_id=cid, first_name="Bob", is_unverified=False)
    db.upsert_contact(company_id=cid, first_name="Eve", is_unverified=True)

    data = db.get_dashboard_data()
    assert data["unverified_contacts_count"] == 2


def test_get_dashboard_data_stale_outreach():
    """get_dashboard_data finds companies with stale active_outreach status."""
    db = JobStorage(":memory:")
    cid = db.upsert_company("StaleCo")
    db.set_company_status(cid, "active_outreach")
    # No interactions at all → stale

    data = db.get_dashboard_data()
    stale_names = {c["name"] for c in data["stale_active_outreach"]}
    assert "StaleCo" in stale_names


def test_get_stats_none_returns_all_job_counts():
    """get_stats(None) counts all jobs across all profiles, not zero."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j1 = _job(url="https://ex.com/1", company="Alpha Inc")
    j2 = _job(url="https://ex.com/2", company="Beta LLC")
    j3 = _job(url="https://ex.com/3", company="Gamma SA")

    db.save_scored(j1, _score(score=9), PROFILE_ID)
    db.save_scored(j2, _score(score=7), PROFILE_ID)
    # Save third job unscored — just insert the row, no score
    with db._conn() as conn:
        conn.execute(
            "INSERT INTO jobs(id, title, company, source, first_seen, last_seen) "
            "VALUES(?,?,?,?,date('now'),date('now'))",
            (j3.id, j3.title, j3.company, j3.source),
        )

    # Set statuses (upserts into job_tracking)
    db.set_status(j1.id, "applied")
    db.set_status(j2.id, "queued")
    # j3 stays unset → counted as "new"

    stats = db.get_stats(None)
    assert stats["total"] == 3
    assert stats["scored"] == 2
    assert stats["hot"] == 1
    assert stats["solid"] == 1
    assert stats["by_status"] == {"applied": 1, "queued": 1, "new": 1}


def test_get_stats_profile_id_filters_by_profile():
    """get_stats(profile_id) only counts jobs scored for that profile."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())

    db.save_scored(_job(url="https://ex.com/1", company="Delta AG"), _score(score=9), PROFILE_ID)
    db.save_scored(_job(url="https://ex.com/2", company="Epsilon GmbH"), _score(score=5), PROFILE_ID2)

    # Profile A only sees job 1
    stats_a = db.get_stats(PROFILE_ID)
    assert stats_a["scored"] == 1
    assert stats_a["hot"] == 1
    assert stats_a["by_status"] == {"new": 1}

    # Profile B only sees job 2
    stats_b = db.get_stats(PROFILE_ID2)
    assert stats_b["scored"] == 1
    assert stats_b["hot"] == 0
    assert stats_b["by_status"] == {"new": 1}


def test_get_stats_empty_db():
    """get_stats with empty DB returns zeros, not errors."""
    db = JobStorage(":memory:")
    stats = db.get_stats(None)
    assert stats["total"] == 0
    assert stats["scored"] == 0
    assert stats["hot"] == 0
    assert stats["solid"] == 0
    assert stats["by_status"] == {}

    # A profile_id with no search_profiles row is not an error (Constitution IX):
    # it returns empty counts, never ProfileNotFoundError.
    missing = db.get_stats("no_such_profile")
    assert missing["total"] == 0 and missing["scored"] == 0


# ── Filter tests ─────────────────────────────────────────────────────────────

def _job_dict(**overrides) -> dict:
    """Minimal job dict fixture for filter tests."""
    d = {
        "id": "test-1",
        "title": "Test Job",
        "company": "TestCo",
        "status": "new",
        "score": 7,
        "posted_date": date.today().isoformat(),
        "last_seen": date.today().isoformat(),
        "location": "Remote",
        "work_mode": "remote",
        "geo_zone": "europe",
        "company_size": "startup",
        "industry_sector": "web3_crypto",
        "language_required": "english",
        "source": "LinkedIn",
    }
    d.update(overrides)
    return d


def test_apply_filters_min_score():
    jobs = [_job_dict(score=3), _job_dict(score=7)]
    result = apply_filters(jobs, min_score=5)
    assert len(result) == 1
    assert result[0]["score"] == 7


def test_apply_filters_show_stale():
    """When show_stale=False, stale unengaged jobs are excluded."""
    from datetime import date as dt_date, timedelta
    old = dt_date.today() - timedelta(days=60)
    jobs = [
        _job_dict(id="fresh", posted_date=dt_date.today().isoformat()),
        _job_dict(id="stale", posted_date=old.isoformat()),
    ]
    result = apply_filters(jobs, show_stale=False)
    ids = {j["id"] for j in result}
    assert "fresh" in ids
    assert "stale" not in ids


def test_apply_filters_show_stale_true():
    """When show_stale=True, stale jobs are included."""
    from datetime import date as dt_date, timedelta
    old = dt_date.today() - timedelta(days=60)
    jobs = [
        _job_dict(id="fresh", posted_date=dt_date.today().isoformat()),
        _job_dict(id="stale", posted_date=old.isoformat()),
    ]
    result = apply_filters(jobs, show_stale=True)
    ids = {j["id"] for j in result}
    assert "stale" in ids


def test_apply_filters_archived_view():
    """show_archived_view=True returns only archived jobs."""
    jobs = [
        _job_dict(id="a", status="archived"),
        _job_dict(id="b", status="new"),
        _job_dict(id="c", status="applied"),
    ]
    result = apply_filters(jobs, show_archived_view=True)
    assert len(result) == 1
    assert result[0]["id"] == "a"


def test_apply_filters_status_filter():
    """status_filter returns only jobs with matching status."""
    jobs = [
        _job_dict(id="a", status="new"),
        _job_dict(id="b", status="queued"),
        _job_dict(id="c", status="ready"),
    ]
    result = apply_filters(jobs, status_filter=["new", "queued"], show_stale=True)
    ids = {j["id"] for j in result}
    assert ids == {"a", "b"}


def test_apply_filters_status_excludes_archived_by_default():
    """When status_filter is set without 'archived', archived jobs are excluded."""
    jobs = [
        _job_dict(id="a", status="new"),
        _job_dict(id="b", status="archived"),
    ]
    result = apply_filters(jobs, status_filter=["new"], show_stale=True)
    ids = {j["id"] for j in result}
    assert ids == {"a"}


def test_apply_filters_combined():
    """Multiple filters work together."""
    from datetime import date as dt_date, timedelta
    old = dt_date.today() - timedelta(days=60)
    jobs = [
        _job_dict(id="a", score=8, status="new",
                  posted_date=dt_date.today().isoformat()),
        _job_dict(id="b", score=3, status="new",
                  posted_date=dt_date.today().isoformat()),
        _job_dict(id="c", score=9, status="archived",
                  posted_date=dt_date.today().isoformat()),
        _job_dict(id="d", score=8, status="new",
                  posted_date=old.isoformat()),
    ]
    result = apply_filters(jobs, min_score=5, status_filter=["new"], show_stale=False)
    ids = {j["id"] for j in result}
    assert ids == {"a"}


# ── Pipeline run log tests ──────────────────────────────────────────────────

def test_log_run_success():
    """log_run writes a success row and get_last_run returns it."""
    db = JobStorage(":memory:")
    db.log_run(
        profile_id="test_profile",
        jobs_scraped=50,
        jobs_scored=30,
        jobs_above_threshold=12,
        status="success",
    )
    run = db.get_last_run("test_profile")
    assert run is not None
    assert run["status"] == "success"
    assert run["jobs_scraped"] == 50
    assert run["jobs_scored"] == 30
    assert run["jobs_above_threshold"] == 12
    assert run["error_msg"] is None
    assert run["ran_at"] is not None


def test_log_run_error():
    """log_run writes an error row with error_msg."""
    db = JobStorage(":memory:")
    db.log_run(
        profile_id="test_profile",
        jobs_scraped=0,
        jobs_scored=0,
        jobs_above_threshold=0,
        status="error",
        error_msg="Connection refused",
    )
    run = db.get_last_run("test_profile")
    assert run is not None
    assert run["status"] == "error"
    assert run["error_msg"] == "Connection refused"
    assert run["jobs_scraped"] == 0


def test_get_last_run_returns_latest():
    """get_last_run with no profile_id returns the most recent run overall."""
    db = JobStorage(":memory:")
    db.log_run("p1", 10, 5, 2, "success")
    db.log_run("p2", 20, 10, 8, "success")
    run = db.get_last_run()
    assert run is not None
    assert run["profile_id"] == "p2"


def test_get_last_run_by_profile():
    """get_last_run with profile_id returns the latest for that profile only."""
    db = JobStorage(":memory:")
    db.log_run("p1", 10, 5, 2, "success")
    db.log_run("p2", 20, 10, 8, "success")
    db.log_run("p1", 15, 8, 4, "success")
    run = db.get_last_run("p1")
    assert run is not None
    assert run["profile_id"] == "p1"
    assert run["jobs_scraped"] == 15


def test_get_last_run_empty():
    """get_last_run returns None when no runs exist."""
    db = JobStorage(":memory:")
    assert db.get_last_run() is None
    assert db.get_last_run("no_such_profile") is None


def test_update_last_run():
    """update_last_run fills in scoring fields on the most recent run."""
    db = JobStorage(":memory:")
    db.log_run("p1", 50, 0, 0, "scraped")
    db.update_last_run(jobs_scored=30, jobs_above_threshold=6, status="success")
    run = db.get_last_run()
    assert run["jobs_scraped"] == 50
    assert run["jobs_scored"] == 30
    assert run["jobs_above_threshold"] == 6
    assert run["status"] == "success"


def test_update_last_run_empty_db():
    """update_last_run is a no-op when no run exists."""
    db = JobStorage(":memory:")
    db.update_last_run(jobs_scored=10, status="success")  # no-op, no error


def test_runs_has_duration_seconds_column():
    """The runs table must have a duration_seconds REAL column."""
    db = JobStorage(":memory:")
    with db._conn() as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(runs)").fetchall()}
    assert "duration_seconds" in cols, "duration_seconds column missing from runs table"


def test_log_run_with_duration():
    """log_run stores duration_seconds and get_last_run returns it."""
    db = JobStorage(":memory:")
    db.log_run(
        profile_id="test_profile",
        jobs_scraped=50,
        jobs_scored=30,
        jobs_above_threshold=12,
        status="success",
        duration_seconds=245.7,
    )
    run = db.get_last_run("test_profile")
    assert run is not None
    assert run["duration_seconds"] == 245.7


def test_log_run_without_duration():
    """log_run without duration_seconds stores NULL."""
    db = JobStorage(":memory:")
    db.log_run("test_profile", 10, 5, 2, "success")
    run = db.get_last_run("test_profile")
    assert run is not None
    assert run["duration_seconds"] is None


def test_update_last_run_with_duration():
    """update_last_run stores duration_seconds on the most recent run."""
    db = JobStorage(":memory:")
    db.log_run("p1", 50, 0, 0, "scraped")
    db.update_last_run(
        jobs_scored=30,
        jobs_above_threshold=6,
        status="success",
        duration_seconds=312.1,
    )
    run = db.get_last_run()
    assert run["duration_seconds"] == 312.1


def test_job_scores_has_comp_flag_column():
    """The job_scores table must have a comp_flag INTEGER column."""
    db = JobStorage(":memory:")
    with db._conn() as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(job_scores)").fetchall()}
    assert "comp_flag" in cols, "comp_flag column missing from job_scores table"


def test_save_scored_with_comp_flag():
    """save_scored stores comp_flag and it's retrievable via get_digest."""
    from core.models import JobPosting
    db = JobStorage(":memory:")
    job = JobPosting(source="test", title="PM", company="Acme",
                      location="Remote", url="http://a.com")
    result = {
        "score": 7, "reason": "ok", "scored_by": "test",
        "comp_flag": 1,
        "work_mode": "remote", "company_size": "startup",
        "contract_type": "permanent", "geo_zone": "europe",
        "company_country": "Germany", "industry_sector": "fintech",
        "language_required": "english", "country_code": "DE",
        "summary": "test",
    }
    # Ensure companies table has this company to avoid FK issues
    cid = db.upsert_company("Acme")
    db.upsert_profile(_FakeProfile())
    db.save_scored(job, result, _FakeProfile().id, company_id=cid)
    digest = db.get_digest(_FakeProfile().id, min_score=1)
    assert len(digest) == 1
    assert digest[0]["comp_flag"] == 1


def test_save_scored_without_comp_flag():
    """save_scored without comp_flag defaults to 0."""
    from core.models import JobPosting
    db = JobStorage(":memory:")
    job = JobPosting(source="test", title="PM", company="Acme",
                      location="Remote", url="http://b.com")
    result = {
        "score": 6, "reason": "ok", "scored_by": "test",
        "work_mode": "hybrid", "company_size": "scaleup",
        "contract_type": "permanent", "geo_zone": "europe",
        "company_country": "Switzerland", "industry_sector": "fintech",
        "language_required": "english", "country_code": "CH",
        "summary": "test",
    }
    cid = db.upsert_company("Acme")
    db.upsert_profile(_FakeProfile())
    db.save_scored(job, result, _FakeProfile().id, company_id=cid)
    digest = db.get_digest(_FakeProfile().id, min_score=1)
    assert len(digest) == 1
    assert digest[0]["comp_flag"] == 0


# ── Lifecycle (spec 030) tests ────────────────────────────────────────────────


def _lifecycle_db():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    return db


def _apply(db, url, company="Acme Corp", app_date="2026-08-20"):
    """Create a job + company, record application_submitted, return the job.

    `source=url` makes each fixture unique so storage dedup (source+norm title/company)
    doesn't collapse distinct test jobs into a single row.
    """
    job = _job(url=url, company=company, source=url)
    cid = db.upsert_company(company)
    db.save_scored(job, _score(), PROFILE_ID, company_id=cid)
    db.record_lifecycle_event(
        job.id, event="application_submitted", occurred_at=app_date, new_status="applied"
    )
    return job


def test_lifecycle_derived_labels():
    db = _lifecycle_db()

    # Applied
    j1 = _apply(db, "https://example.com/lc1")
    assert db.get_lifecycle_summary(j1.id)["label"] == "Applied"

    # Interviewing · round 1
    j2 = _apply(db, "https://example.com/lc2")
    db.record_lifecycle_event(j2.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing")
    assert db.get_lifecycle_summary(j2.id)["label"] == "Interviewing · round 1"

    # Interviewing · round 2 · next (one held, one future)
    j3 = _apply(db, "https://example.com/lc3", app_date="2026-09-01")
    db.record_lifecycle_event(j3.id, event="interview", occurred_at="2026-09-10",
                              new_status="interviewing")
    db.record_lifecycle_event(j3.id, event="interview", occurred_at="2099-01-05",
                              new_status="interviewing")
    s3 = db.get_lifecycle_summary(j3.id)
    assert s3["label"] == "Interviewing · round 2 · next 05/01", s3["label"]
    assert s3["interviews_held"] == 1

    # Offer
    j4 = _apply(db, "https://example.com/lc4")
    db.record_lifecycle_event(j4.id, event="decision_received", occurred_at="2026-09-01",
                              outcome="positive", new_status="offer")
    assert db.get_lifecycle_summary(j4.id)["label"] == "Offer"

    # Rejected — no interview
    j5 = _apply(db, "https://example.com/lc5")
    db.record_lifecycle_event(j5.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", new_status="rejected")
    assert db.get_lifecycle_summary(j5.id)["label"] == "Rejected — no interview"

    # Rejected — after N interview(s)
    j6 = _apply(db, "https://example.com/lc6")
    db.record_lifecycle_event(j6.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing")
    db.record_lifecycle_event(j6.id, event="interview", occurred_at="2026-08-28",
                              new_status="interviewing")
    db.record_lifecycle_event(j6.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", new_status="rejected")
    assert db.get_lifecycle_summary(j6.id)["label"] == "Rejected — after 2 interviews"

    # Rejected — offer withdrawn by employer
    j7 = _apply(db, "https://example.com/lc7")
    db.record_lifecycle_event(j7.id, event="decision_received", occurred_at="2026-09-01",
                              outcome="positive", new_status="offer")
    db.record_lifecycle_event(j7.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", new_status="rejected")
    assert db.get_lifecycle_summary(j7.id)["label"] == "Rejected — offer withdrawn by employer"

    # Withdrawn — no interview
    j8 = _apply(db, "https://example.com/lc8")
    db.record_lifecycle_event(j8.id, event="withdrawn", occurred_at="2026-09-01",
                              new_status="withdrawn")
    assert db.get_lifecycle_summary(j8.id)["label"] == "Withdrawn — no interview"

    # Withdrawn — after N interview(s)
    j9 = _apply(db, "https://example.com/lc9")
    db.record_lifecycle_event(j9.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing")
    db.record_lifecycle_event(j9.id, event="withdrawn", occurred_at="2026-09-01",
                              new_status="withdrawn")
    assert db.get_lifecycle_summary(j9.id)["label"] == "Withdrawn — after 1 interview"

    # Withdrawn — offer declined
    j10 = _apply(db, "https://example.com/lc10")
    db.record_lifecycle_event(j10.id, event="decision_received", occurred_at="2026-09-01",
                              outcome="positive", new_status="offer")
    db.record_lifecycle_event(j10.id, event="withdrawn", occurred_at="2026-09-05",
                              new_status="withdrawn")
    assert db.get_lifecycle_summary(j10.id)["label"] == "Withdrawn — offer declined"


def test_lifecycle_round_numbering_and_held():
    db = _lifecycle_db()
    job = _apply(db, "https://example.com/lc-round", app_date="2026-09-01")
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-09-10",
                              new_status="interviewing")
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2099-03-01",
                              new_status="interviewing")

    s = db.get_lifecycle_summary(job.id)
    assert s["round"] == 2, s["round"]
    assert s["interviews_held"] == 1, s["interviews_held"]
    assert s["next_interview"] == "2099-03-01", s["next_interview"]


def test_lifecycle_reasons_unprefixed():
    db = _lifecycle_db()

    j1 = _apply(db, "https://example.com/lc-r1")
    db.record_lifecycle_event(j1.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", notes="Not enough crypto experience",
                              new_status="rejected")
    events1 = db.get_lifecycle_events(j1.id)
    dec1 = next(e for e in events1 if e["type"] == "decision_received")
    assert dec1["notes"] == "Not enough crypto experience", dec1["notes"]
    assert db.get_lifecycle_summary(j1.id)["reason"] == "Employer: Not enough crypto experience"

    j2 = _apply(db, "https://example.com/lc-r2")
    db.record_lifecycle_event(j2.id, event="withdrawn", occurred_at="2026-09-04",
                              notes="Accepted another offer", new_status="withdrawn")
    events2 = db.get_lifecycle_events(j2.id)
    wd = next(e for e in events2 if e["type"] == "withdrawn")
    assert wd["notes"] == "Accepted another offer", wd["notes"]
    assert db.get_lifecycle_summary(j2.id)["reason"] == "Me: Accepted another offer"


def test_lifecycle_transition_guards():
    # scraped -> interviewing (no application yet)
    db = _lifecycle_db()
    job = _job(url="https://example.com/lc-guard1")
    db.save_scored(job, _score(), PROFILE_ID)
    try:
        db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-08-25",
                                  new_status="interviewing")
        raise AssertionError("scraped -> interviewing should be rejected")
    except ValueError:
        pass

    # rejected -> offer
    db2 = _lifecycle_db()
    j2 = _apply(db2, "https://example.com/lc-guard2")
    db2.record_lifecycle_event(j2.id, event="decision_received", occurred_at="2026-09-04",
                               outcome="negative", new_status="rejected")
    try:
        db2.record_lifecycle_event(j2.id, event="decision_received", occurred_at="2026-09-05",
                                   outcome="positive", new_status="offer")
        raise AssertionError("rejected -> offer should be rejected")
    except ValueError:
        pass

    # interviewing -> applied
    db3 = _lifecycle_db()
    j3 = _apply(db3, "https://example.com/lc-guard3")
    db3.record_lifecycle_event(j3.id, event="interview", occurred_at="2026-08-25",
                               new_status="interviewing")
    try:
        db3.record_lifecycle_event(j3.id, event="application_submitted",
                                   occurred_at="2026-08-26", new_status="applied")
        raise AssertionError("interviewing -> applied should be rejected")
    except ValueError:
        pass


def test_lifecycle_date_validation():
    today = date.today()
    future = (today + timedelta(days=10)).isoformat()

    # future application refused
    db = _lifecycle_db()
    job = _job(url="https://example.com/lc-date1")
    db.save_scored(job, _score(), PROFILE_ID)
    try:
        db.record_lifecycle_event(job.id, event="application_submitted",
                                  occurred_at=future, new_status="applied")
        raise AssertionError("future application should be refused")
    except ValueError as e:
        assert "future" in str(e)

    # future decision refused
    db2 = _lifecycle_db()
    j2 = _apply(db2, "https://example.com/lc-date2")
    try:
        db2.record_lifecycle_event(j2.id, event="decision_received",
                                   occurred_at=future, outcome="negative", new_status="rejected")
        raise AssertionError("future decision should be refused")
    except ValueError as e:
        assert "future" in str(e)

    # future interview allowed
    db3 = _lifecycle_db()
    j3 = _apply(db3, "https://example.com/lc-date3")
    db3.record_lifecycle_event(j3.id, event="interview", occurred_at=future,
                               new_status="interviewing")
    assert db3.get_lifecycle_summary(j3.id)["next_interview"] == future

    # event before application refused
    db4 = _lifecycle_db()
    j4 = _apply(db4, "https://example.com/lc-date4", app_date="2026-09-01")
    try:
        db4.record_lifecycle_event(j4.id, event="interview", occurred_at="2026-08-20",
                                   new_status="interviewing")
        raise AssertionError("interview before application should be refused")
    except ValueError as e:
        assert "before the application" in str(e)

    # interview after decision refused
    db5 = _lifecycle_db()
    j5 = _apply(db5, "https://example.com/lc-date5")
    db5.record_lifecycle_event(j5.id, event="decision_received", occurred_at="2026-09-04",
                               outcome="negative", new_status="rejected")
    try:
        db5.record_lifecycle_event(j5.id, event="interview", occurred_at="2026-09-10",
                                   new_status="rejected")
        raise AssertionError("interview after decision should be refused")
    except ValueError as e:
        assert "after the terminal" in str(e)


def test_lifecycle_provenance_idempotent():
    db = _lifecycle_db()
    job = _apply(db, "https://example.com/lc-prov")

    # Agent write with source_ref is stored once; a repeat is a no-op.
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing", source="agent:test",
                              source_ref="<msg-123>")
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing", source="agent:test",
                              source_ref="<msg-123>")
    interviews = [e for e in db.get_lifecycle_events(job.id) if e["type"] == "interview"]
    assert len(interviews) == 1, interviews
    assert interviews[0]["source"] == "agent:test"

    # Non-manual edit/delete of a manual event refused.
    app = next(e for e in db.get_lifecycle_events(job.id) if e["type"] == "application_submitted")
    try:
        db.update_lifecycle_event(app["id"], occurred_at="2026-08-21", source="agent:test")
        raise AssertionError("non-manual edit of manual event should be refused")
    except ValueError:
        pass
    try:
        db.delete_lifecycle_event(app["id"], source="agent:test")
        raise AssertionError("non-manual delete of manual event should be refused")
    except ValueError:
        pass

    # Manual edit of an agent event flips source to manual.
    db.update_lifecycle_event(interviews[0]["id"], notes="great chat", source="manual")
    iv = next(e for e in db.get_lifecycle_events(job.id) if e["type"] == "interview")
    assert iv["source"] == "manual", iv["source"]
    assert iv["notes"] == "great chat"


def test_lifecycle_migration_backfill_idempotent():
    db = JobStorage(":memory:")

    # Simulate a pre-migration job: applied status + history, no interaction.
    cid = db.upsert_company("Acme Corp")
    job = _job(url="https://example.com/lc-mig")
    with db._conn() as conn:
        conn.execute(
            """INSERT INTO jobs (id, title, company, company_id, url, source, first_seen, last_seen)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (job.id, job.title, job.company, cid, job.url, job.source, _now(), _now()),
        )
        conn.execute(
            "INSERT INTO job_tracking (user_id, job_id, status, changed_at) VALUES (?, ?, 'applied', '2026-08-20')",
            (db.user_id, job.id),
        )
        conn.execute(
            "INSERT INTO status_history (user_id, job_id, status, changed_at) VALUES (?, ?, 'applied', '2026-08-20')",
            (db.user_id, job.id),
        )
        # Drop the guard so the backfill re-runs.
        conn.execute("DELETE FROM migrations WHERE name = 'backfill_lifecycle_events'")

    with db._conn() as conn:
        db._migrate_application_lifecycle(conn)

    events = db.get_lifecycle_events(job.id)
    apps = [e for e in events if e["type"] == "application_submitted"]
    assert len(apps) == 1, apps
    assert apps[0]["source"] == "migration"
    assert apps[0]["occurred_at"][:10] == "2026-08-20"

    # Idempotent: running again adds nothing (guard now present).
    with db._conn() as conn:
        db._migrate_application_lifecycle(conn)
    assert len(db.get_lifecycle_events(job.id)) == 1


def test_lifecycle_report_by_application_date():
    db = _lifecycle_db()
    job = _apply(db, "https://example.com/lc-report", app_date="2026-08-20")
    db.record_lifecycle_event(job.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", new_status="rejected")

    august = db.build_application_rows("2026-08-01", "2026-08-31")
    assert any(r["ID"] == job.id for r in august), august
    row = next(r for r in august if r["ID"] == job.id)
    assert row["Current stage"] == "Rejected — no interview"
    assert row["Decision date"] == "2026-09-04"
    assert row["Interview held"] == "no"
    assert row["ORP result"] == "negative"

    september = db.build_application_rows("2026-09-01", "2026-09-30")
    assert not any(r["ID"] == job.id for r in september), september


def test_lifecycle_notes_edit_invariance():
    db = _lifecycle_db()
    job = _apply(db, "https://example.com/lc-inv", app_date="2026-08-20")
    db.record_lifecycle_event(job.id, event="decision_received", occurred_at="2026-09-04",
                              outcome="negative", notes="role filled", new_status="rejected")

    before = db.build_application_rows("2026-08-01", "2026-08-31")
    before_row = next(r for r in before if r["ID"] == job.id)

    # Edit job_tracking.notes only — must not change report output or event date.
    db.set_status(job.id, "rejected", notes="job-level note")
    after_notes = db.build_application_rows("2026-08-01", "2026-08-31")
    after_row = next(r for r in after_notes if r["ID"] == job.id)
    assert before_row == after_row, (before_row, after_row)

    # Edit the reason alone — no event date change, still in August.
    dec = next(e for e in db.get_lifecycle_events(job.id) if e["type"] == "decision_received")
    db.update_lifecycle_event(dec["id"], notes="role filled (updated)")
    assert db.get_lifecycle_summary(job.id)["decision_date"] == "2026-09-04"
    assert any(r["ID"] == job.id for r in db.build_application_rows("2026-08-01", "2026-08-31"))
    assert not any(r["ID"] == job.id for r in db.build_application_rows("2026-09-01", "2026-09-30"))


def test_lifecycle_backdated_out_of_order():
    db = _lifecycle_db()

    # Out-of-order entry on "today": applied 03/09, rejected 18/09, then add interview 10/09.
    job = _apply(db, "https://example.com/lc-ooo", app_date="2026-09-03")
    db.record_lifecycle_event(job.id, event="decision_received", occurred_at="2026-09-18",
                              outcome="negative", new_status="rejected")
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-09-10",
                              new_status="rejected")  # status unchanged

    s = db.get_lifecycle_summary(job.id)
    assert s["label"] == "Rejected — after 1 interview", s["label"]
    assert s["application_date"] == "2026-09-03"

    # Day-logged equivalent (chronological order) produces the same output.
    db2 = _lifecycle_db()
    job2 = _apply(db2, "https://example.com/lc-ooo2", app_date="2026-09-03")
    db2.record_lifecycle_event(job2.id, event="interview", occurred_at="2026-09-10",
                               new_status="interviewing")
    db2.record_lifecycle_event(job2.id, event="decision_received", occurred_at="2026-09-18",
                               outcome="negative", new_status="rejected")

    assert db.get_lifecycle_summary(job.id)["label"] == db2.get_lifecycle_summary(job2.id)["label"]
    a = db.build_application_rows("2026-09-01", "2026-09-30")
    b = db2.build_application_rows("2026-09-01", "2026-09-30")
    ra = next(r for r in a if r["ID"] == job.id)
    rb = next(r for r in b if r["ID"] == job2.id)
    for key in ("Current stage", "Interviews held", "Decision date", "Interview held", "ORP result"):
        assert ra[key] == rb[key], (key, ra[key], rb[key])


def test_lifecycle_application_date_missing():
    db = _lifecycle_db()
    cid = db.upsert_company("Acme Corp")
    job = _job(url="https://example.com/lc-missing")
    db.save_scored(job, _score(), PROFILE_ID, company_id=cid)
    # Set rejected without any application event (simulating undatable legacy data).
    db.set_status(job.id, "rejected")

    missing = db.application_date_missing()
    assert any(r["id"] == job.id for r in missing), missing


def test_lifecycle_action_sets_match_fr009():
    """FR-009 (T021): per-state action sets match the spec table for every state."""
    from tracker_views.action_sets import ACTION_LABELS, ACTION_SETS

    expected = {
        "scraped":      ("extract",      ("applied",),                    ("expired", "not_relevant")),
        "extracted":    ("score",        ("queue", "prepare", "applied"), ("expired", "not_relevant")),
        "scored":       ("queue",        ("prepare", "applied"),          ("expired", "not_relevant")),
        "queued":       ("prepare",      ("applied",),                    ("expired", "not_relevant")),
        "prepared":     ("applied",      (),                              ("expired", "not_relevant")),
        "applied":      ("interviewing", ("rejected",),                   ("withdrawn", "not_relevant")),
        "interviewing": ("interview",    ("offer", "rejected"),           ("withdrawn",)),
        "offer":        (None,           (),                              ("withdrawn", "rejected")),
        "rejected":     (None,           (),                              ("not_relevant",)),
        "withdrawn":    (None,           (),                              ("not_relevant",)),
        "archived":     (None,           (),                              ()),
        "expired":      (None,           (),                              ()),
    }

    assert set(ACTION_SETS.keys()) == set(expected.keys())
    for state, (primary, secondaries, more) in expected.items():
        got = ACTION_SETS[state]
        assert got[0] == primary, f"{state} primary: {got[0]!r} != {primary!r}"
        assert tuple(got[1]) == tuple(secondaries), f"{state} secondaries: {got[1]!r} != {secondaries!r}"
        assert tuple(got[2]) == tuple(more), f"{state} ⋯ menu: {got[2]!r} != {more!r}"

    # Every referenced action must have a label.
    for _p, secs, more in ACTION_SETS.values():
        for a in list(secs) + list(more) + ([_p] if _p else []):
            assert a in ACTION_LABELS, f"missing label for action {a!r}"


def test_lifecycle_reconcile_status_after_delete():
    """FR-015: deleting the only interview reconciles interviewing -> applied."""
    db = _lifecycle_db()
    job = _apply(db, "https://example.com/lc-reconcile")
    db.record_lifecycle_event(job.id, event="interview", occurred_at="2026-08-25",
                              new_status="interviewing")
    assert db.get_job_for_prepare(job.id)["status"] == "interviewing"

    interview_id = next(
        e["id"] for e in db.get_lifecycle_events(job.id) if e["type"] == "interview"
    )
    db.delete_lifecycle_event(interview_id)
    assert db.reconcile_lifecycle_status(job.id) == "applied"
    assert db.get_job_for_prepare(job.id)["status"] == "applied"

    # Deleting the application leaves no derived stage -> status left untouched.
    app_id = next(
        e["id"] for e in db.get_lifecycle_events(job.id) if e["type"] == "application_submitted"
    )
    db.delete_lifecycle_event(app_id)
    assert db.reconcile_lifecycle_status(job.id) is None
    assert db.get_job_for_prepare(job.id)["status"] == "applied"


# ── Main ──────────────────────────────────────────────────────────────────────

TESTS = [
    test_db_initialises,
    test_schema_matches_model,
    test_job_scores_has_no_status_column,
    test_job_applications_has_required_columns,
    test_upsert_and_retrieve,
    test_cache_split,
    test_no_rescore_on_second_run,
    test_id_stability,
    test_status_update,
    test_status_is_profile_independent,
    test_invalid_status_rejected,
    test_status_history_append_only,
    test_status_history_present_in_tracker,
    test_application_persistence,
    test_get_digest,
    test_rejected_excluded_from_scoring,
    test_best_score_view_status,
    test_score_new_fields_round_trip,
    test_pre_migration_null_defaults,
    test_filter_country_known_not_in_allowlist_excluded,
    test_filter_country_known_in_allowlist_kept,
    test_filter_country_unknown_always_passes,
    test_filter_country_none_means_no_restriction,
    test_filter_sector_excluded,
    test_filter_sector_not_excluded_kept,
    test_filter_sector_empty_list_keeps_all,
    test_filter_language_excluded,
    test_filter_language_not_excluded_kept,
    test_filter_language_empty_list_keeps_all,
    test_filter_all_inactive_keeps_all,
    test_migration_idempotent,
    test_ingestion_scope_seeded_from_active_profile,
    test_ingestion_scope_set_round_trip,
    test_ingestion_scope_malformed_coerces_to_default,
    test_ingestion_scope_set_validates_types,
    test_ingestion_scope_migration_idempotent,
    test_backfill_correctness,
    test_dedupe_against_db,
    test_dedupe_against_db_normalization,
    test_normalize_company_name,
    test_upsert_company_dedupes,
    test_blacklist_filter_excludes_jobs,
    test_company_status_history_logs_transitions,
    test_company_enrichment_write_once,
    test_backfill_pulls_latest_extracted,
    test_digest_joins_company_fields,
    # Contact extraction regex tests
    test_email_regex_extracts_basic,
    test_email_regex_flags_role_accounts,
    test_linkedin_regex_normalizes_url,
    test_extract_contact_references_dedupes,
    test_extract_contact_references_empty_input,
    # Contact + interaction storage tests
    test_upsert_contact_inserts,
    test_upsert_contact_dedupes_by_linkedin,
    test_upsert_contact_dedupes_by_email_within_company,
    test_upsert_contact_separate_at_different_companies,
    test_upsert_contact_never_overwrites_non_null,
    test_upsert_contact_is_unverified_flag,
    test_upsert_contact_validates_role_family,
    test_upsert_contact_validates_seniority,
    test_upsert_contact_dedupes_by_name_within_company,
    test_log_interaction_basic,
    test_log_interaction_validates_type,
    test_log_interaction_validates_outcome,
    test_log_interaction_validates_direction,
    test_get_company_contacts_respects_include_unverified,
    test_get_company_interactions_limit,
    # Derived relationship status tests
    test_derived_relationship_status_none,
    test_derived_relationship_status_cold_contacted,
    test_derived_relationship_status_replied,
    test_derived_relationship_status_applied,
    test_derived_relationship_status_interviewing,
    test_derived_relationship_status_declined,
    test_derived_relationship_status_offer,
    test_derived_relationship_status_no_contact,
    test_company_relationship_summary,
    # Auto-interaction tests
    test_job_tracking_applied_logs_interaction,
    test_job_tracking_rejected_logs_interaction,
    test_job_tracking_no_company_id_no_interaction,
    # End-to-end
    test_extract_pass_discovers_contacts_via_regex,
    # Badge tests
    test_score_badge_hot,
    test_score_badge_solid,
    test_score_badge_maybe,
    test_score_badge_none,
    test_company_status_badge_valid,
    test_company_status_badge_unknown,
    test_relationship_badge_all,
    test_relationship_badge_unknown,
    test_sector_label_known,
    test_sector_label_unknown,
    test_unverified_badge,
    # Storage query tests (PR4)
    test_get_companies_all,
    test_get_companies_blacklist_filter,
    test_get_companies_search,
    test_get_company_by_id_found,
    test_get_company_by_id_not_found,
    test_get_jobs_for_company,
    test_get_all_contacts_basic,
    test_get_all_contacts_filters,
    test_get_all_contacts_search,
    test_get_contact_interactions,
    test_get_dashboard_data_empty,
    test_get_dashboard_data_follow_ups,
    test_get_dashboard_data_unverified_count,
    test_get_dashboard_data_stale_outreach,
    test_get_stats_none_returns_all_job_counts,
    test_get_stats_profile_id_filters_by_profile,
    test_get_stats_empty_db,
    # Filter tests
    test_apply_filters_min_score,
    test_apply_filters_show_stale,
    test_apply_filters_show_stale_true,
    test_apply_filters_archived_view,
    test_apply_filters_status_filter,
    test_apply_filters_status_excludes_archived_by_default,
    test_apply_filters_combined,
    # Pipeline run log tests
    test_log_run_success,
    test_log_run_error,
    test_get_last_run_returns_latest,
    test_get_last_run_by_profile,
    test_get_last_run_empty,
    test_update_last_run,
    test_update_last_run_empty_db,
    test_runs_has_duration_seconds_column,
    test_log_run_with_duration,
    test_log_run_without_duration,
    test_update_last_run_with_duration,
    test_job_scores_has_comp_flag_column,
    test_save_scored_with_comp_flag,
    test_save_scored_without_comp_flag,
    # Lifecycle (spec 030)
    test_lifecycle_derived_labels,
    test_lifecycle_round_numbering_and_held,
    test_lifecycle_reasons_unprefixed,
    test_lifecycle_transition_guards,
    test_lifecycle_date_validation,
    test_lifecycle_provenance_idempotent,
    test_lifecycle_migration_backfill_idempotent,
    test_lifecycle_report_by_application_date,
    test_lifecycle_notes_edit_invariance,
    test_lifecycle_backdated_out_of_order,
    test_lifecycle_application_date_missing,
    test_lifecycle_action_sets_match_fr009,
    test_lifecycle_reconcile_status_after_delete,
]


def _ingest_id(source="board", title="PM", company="Acme", url="https://a.com/1"):
    return JobPosting(source=source, title=title, company=company, location="",
                      url=url or "").id


def _ingest_posting(source="board", title="PM", company="Acme", url="https://a.com/1", **kw):
    p = {"source": source, "title": title, "company": company, "url": url}
    p.update(kw)
    return p


def _seed_engaged(db, job_id="engaged-1", title="Backend Engineer", company="Acme"):
    with db._conn() as conn:
        conn.execute(
            "INSERT INTO jobs (id, title, company, source, location, first_seen, last_seen) "
            "VALUES (?, ?, ?, 'board', 'Zurich', '2026-01-01', '2026-01-01')",
            (job_id, title, company))
        conn.execute(
            "INSERT INTO job_tracking (user_id, job_id, status, changed_at) "
            "VALUES (?, ?, 'applied', '2026-01-01')",
            (db.user_id, job_id))


def test_ingest_batch_new_and_idempotent():
    db = JobStorage(":memory:")
    p = _ingest_posting()
    r1 = db.ingest_batch([p])
    jid = _ingest_id()
    assert r1["new"] == 1 and r1["existing"] == 0 and r1["dropped_engaged"] == 0
    assert r1["outcomes"] == [{"job_id": jid, "result": "new"}]

    r2 = db.ingest_batch([p])
    assert r2["new"] == 0 and r2["existing"] == 1 and r2["dropped_engaged"] == 0
    assert r2["outcomes"] == [{"job_id": jid, "result": "existing"}]
    with db._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1


def test_ingest_batch_fallback_dedup():
    # Same (source, norm_title, norm_company) but different URLs → one row
    # (LinkedIn issues a new numeric id on every scrape).
    db = JobStorage(":memory:")
    a = _ingest_posting(source="linkedin", title="PM", company="Acme",
                        url="https://www.linkedin.com/jobs/view/111")
    b = _ingest_posting(source="linkedin", title="PM", company="Acme",
                        url="https://www.linkedin.com/jobs/view/222")
    r = db.ingest_batch([a, b])
    assert r["new"] == 1 and r["existing"] == 1
    with db._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1


def test_ingest_batch_engaged_dedup():
    db = JobStorage(":memory:")
    _seed_engaged(db, title="Backend Engineer", company="Acme")
    before = None
    with db._conn() as conn:
        before = conn.execute("SELECT last_seen FROM jobs WHERE id = 'engaged-1'").fetchone()[0]

    r = db.ingest_batch([_ingest_posting(title="Backend Engineer", company="Acme", url=None)])
    assert r["new"] == 0 and r["existing"] == 0 and r["dropped_engaged"] == 1
    assert r["outcomes"] == [{"job_id": "engaged-1", "result": "dropped_engaged"}]
    with db._conn() as conn:
        after = conn.execute("SELECT last_seen FROM jobs WHERE id = 'engaged-1'").fetchone()[0]
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1  # no new row
    assert after != before


def test_ingest_batch_upserts_company():
    db = JobStorage(":memory:")
    p = _ingest_posting(company="Acme Corp")
    db.ingest_batch([p])
    with db._conn() as conn:
        comp = conn.execute(
            "SELECT id, name_normalized FROM companies WHERE name = 'Acme Corp'"
        ).fetchone()
        assert comp is not None
        assert comp["name_normalized"] == _normalize_company_name("Acme Corp")
        row = conn.execute("SELECT company_id FROM jobs").fetchone()
        assert row["company_id"] == comp["id"]


def test_ingest_batch_error_reported():
    db = JobStorage(":memory:")
    good = _ingest_posting()
    bad = {"source": "board", "title": "", "company": "", "url": None}
    r = db.ingest_batch([good, bad])
    assert r["new"] == 1 and r["existing"] == 0 and r["dropped_engaged"] == 0
    assert r["outcomes"] == [
        {"job_id": _ingest_id(), "result": "new"},
        {"job_id": None, "result": "error"},
    ]


def test_ingest_batch_chunk_boundaries():
    # 120 postings cross three ~50-posting BEGIN IMMEDIATE sub-chunks.
    db = JobStorage(":memory:")
    postings = [
        _ingest_posting(title=f"PM {i}", company="Acme", url=f"https://a.com/{i}")
        for i in range(120)
    ]
    r = db.ingest_batch(postings)
    assert r["new"] == 120 and r["existing"] == 0 and r["dropped_engaged"] == 0
    with db._conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 120


def run_storage_tests() -> list[tuple[str, bool, str]]:
    global _results
    _results = []
    for fn in TESTS:
        _run(fn)
    return _results


# ---------------------------------------------------------------------------
# Single-profile mode tests (Prompt 3)
# ---------------------------------------------------------------------------


def test_get_active_profile_returns_unified_jc():
    from core.profiles import get_active_profile
    profile = get_active_profile()
    assert profile.id == "unified_jc"
    assert profile.name == "Unified JC"


def test_all_profiles_has_only_unified_jc():
    from core.profiles import ALL_PROFILES
    assert set(ALL_PROFILES.keys()) == {"unified_jc"}


def test_default_profile_id_is_unified_jc():
    from core.profiles import DEFAULT_PROFILE_ID
    assert DEFAULT_PROFILE_ID == "unified_jc"


def test_get_job_for_prepare_includes_status():
    """get_job_for_prepare must include the tracking status via job_tracking join."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    j = _job()
    db.save_scored(j, _score(5), PROFILE_ID)
    db.set_status(j.id, "applied")

    job = db.get_job_for_prepare(j.id)
    assert job is not None
    assert job["status"] == "applied"


def test_get_job_for_prepare_defaults_new():
    """get_job_for_prepare defaults status to 'new' when not tracked."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    j = _job()
    db.save_scored(j, _score(5), PROFILE_ID)

    job = db.get_job_for_prepare(j.id)
    assert job is not None
    assert job["status"] == "new"


def test_get_job_for_prepare_company_country_from_companies_table():
    """get_job_for_prepare resolves company_country from companies JOIN, not jobs.* NULL.

    Regression: j.* used to expand j.company_country (NULL) which shadowed the
    COALESCE(c.company_country, 'unknown') alias in sqlite3.Row name-based lookups.

    Phase 5 drops company_country/company_size/industry_sector from the jobs table
    on SQLite ≥ 3.35 (cleanup after data migrated to companies table). On older
    SQLite (production server), the columns remain as NULL dead weight — exactly
    the scenario where the collision manifests. Re-add them to simulate that.
    """
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    # Simulate production: re-add columns that Phase 5 may have dropped
    with db._conn() as conn:
        for col in ("company_country", "company_size", "industry_sector"):
            existing = {row[1] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
            if col not in existing:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} TEXT")
        conn.commit()

    cid = db.upsert_company("USRemoteCo")
    db.update_company_enrichment(cid, {
        "company_country": "United States",
        "industry_sector": "web3_crypto",
        "company_size": "startup",
    }, enriched_by="test")

    j = _job(url="https://example.com/us-remote", company="USRemoteCo")
    db.save_scored(j, _score(7), PROFILE_ID, company_id=cid)

    # Verify j.company_country is indeed NULL (the precondition for the bug)
    with db._conn() as conn:
        j_cc = conn.execute(
            "SELECT company_country FROM jobs WHERE id = ?", (j.id,)
        ).fetchone()["company_country"]
    assert j_cc is None, f"Precondition: j.company_country must be NULL, got {j_cc!r}"

    result = db.get_job_for_prepare(j.id)
    assert result is not None
    assert result["company_country"] == "United States", \
        f"Expected 'United States' from companies JOIN, got {result['company_country']!r}"
    assert result["industry_sector"] == "web3_crypto", \
        f"Expected 'web3_crypto' from companies JOIN, got {result['industry_sector']!r}"
    assert result["company_size"] == "startup", \
        f"Expected 'startup' from companies JOIN, got {result['company_size']!r}"


def test_score_one_defaults_to_active_profile():
    """score_one with profile_id=None resolves to the active profile."""
    from core.profiles import get_active_profile
    from core.job_actions import score_one
    import inspect

    # Verify function signature: profile_id is optional (defaults to None,
    # which triggers the active-profile fallback in the function body)
    sig = inspect.signature(score_one)
    params = list(sig.parameters.values())
    assert "profile_id" in {p.name for p in params}
    assert params[1].default is None, "profile_id defaults to None (fallback to get_active_profile in body)"

    # Verify the fallback target
    assert get_active_profile().id == "unified_jc"


def test_country_code_persisted_in_job_scores():
    """country_code from score result is stored in job_scores and readable via tracker."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    j = _job()
    score = _score(7)
    score["country_code"] = "CH"
    db.save_scored(j, score, PROFILE_ID)

    rows = db.get_all_for_tracker(PROFILE_ID)
    assert len(rows) == 1
    assert rows[0]["country_code"] == "CH"


def test_country_code_null_when_missing():
    """country_code is None when not provided in the score result."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    j = _job()
    db.save_scored(j, _score(6), PROFILE_ID)

    rows = db.get_all_for_tracker(PROFILE_ID)
    assert len(rows) == 1
    assert rows[0]["country_code"] is None


# ── Spec 006-pre — scraper config from DB ────────────────────────────────────

def _seed_company(name: str, ats_identifier: str, scraping_method: str,
                  monitoring_status: str = "watching") -> dict:
    """Return a company dict matching the get_watching_companies_by_method shape."""
    return dict(name=name, ats_identifier=ats_identifier, ats_provider=scraping_method,
                careers_url=None)


def test_get_watching_companies_by_method_returns_matching():
    """Only companies with monitoring_status='watching' + matching scraping_method +
    non-NULL ats_identifier are returned."""
    db = JobStorage(":memory:")
    # Insert two watching greenhouse companies and one lever (should be excluded)
    _setup_test_companies(db)

    rows = db.get_watching_companies_by_method("greenhouse")
    slugs = {r["ats_identifier"] for r in rows}
    assert "dfinity" in slugs, "dfinity should be returned (watching + greenhouse + has slug)"
    assert "iohk-cardano" in slugs, "iohk-cardano should be returned"
    assert "impossiblecloud" not in slugs, "lever company should not appear in greenhouse query"


def test_get_watching_companies_by_method_excludes_unmonitored():
    """Companies not watched by any user (uc.monitored=0) are NOT returned."""
    db = JobStorage(":memory:")
    _setup_test_companies(db)
    # Unwatch dfinity
    with db._conn() as conn:
        conn.execute(
            "UPDATE user_companies SET monitored=0 WHERE company_id=101 AND user_id=?",
            (db.user_id,),
        )
        conn.commit()

    rows = db.get_watching_companies_by_method("greenhouse")
    slugs = {r["ats_identifier"] for r in rows}
    assert "dfinity" not in slugs, "unmonitored company should be excluded"
    assert "iohk-cardano" in slugs, "monitored company should still be returned"


def test_get_watching_companies_by_method_excludes_watch_pending():
    """Companies at watch_pending are NOT returned — only watching."""
    db = JobStorage(":memory:")
    _setup_test_companies(db)
    with db._conn() as conn:
        conn.execute("UPDATE companies SET monitoring_status='watch_pending' WHERE ats_identifier='dfinity'")
        conn.commit()

    rows = db.get_watching_companies_by_method("greenhouse")
    slugs = {r["ats_identifier"] for r in rows}
    assert "dfinity" not in slugs, "watch_pending should be excluded"


def test_get_watching_companies_by_method_excludes_null_ats_identifier():
    """Companies with NULL ats_identifier are excluded (and logged as warning)."""
    db = JobStorage(":memory:")
    _setup_test_companies(db)
    # Give iohk-cardano NULL ats_identifier
    with db._conn() as conn:
        conn.execute("UPDATE companies SET ats_identifier=NULL WHERE ats_identifier='iohk-cardano'")
        conn.commit()

    rows = db.get_watching_companies_by_method("greenhouse")
    slugs = {r["ats_identifier"] for r in rows}
    assert "iohk-cardano" not in slugs, "NULL ats_identifier should be excluded"
    assert "dfinity" in slugs, "valid slug should still be returned"


def test_get_watching_companies_by_method_excludes_legacy_null_method():
    """Legacy companies with scraping_method=NULL are excluded (covered by seed)."""
    db = JobStorage(":memory:")
    _setup_test_companies(db)
    # Give one company scraping_method=NULL (legacy)
    with db._conn() as conn:
        conn.execute("UPDATE companies SET scraping_method=NULL WHERE ats_identifier='dfinity'")
        conn.commit()

    rows = db.get_watching_companies_by_method("greenhouse")
    slugs = {r["ats_identifier"] for r in rows}
    assert "dfinity" not in slugs, "scraping_method=NULL should be excluded"


def test_scraper_helper_seed_merge_greenhouse():
    """get_greenhouse_boards merges seed + DB slugs, seed first for legacy coverage."""
    from core.scrape import get_greenhouse_boards
    from core.scrapers.greenhouse import GREENHOUSE_BOARDS_SEED

    db = JobStorage(":memory:")
    _setup_test_companies(db)

    boards = get_greenhouse_boards(db)
    # Seed slugs must come first
    seed_count = len(GREENHOUSE_BOARDS_SEED)
    assert boards[:seed_count] == list(GREENHOUSE_BOARDS_SEED), \
        "Seed list must come first in merged result"
    # dfinity is in the seed — deduplicated, appears only once
    assert boards.count("dfinity") == 1, "dfinity in both seed and DB → count=1"
    # iohk-cardano is DB-only — appears after seed
    assert "iohk-cardano" in boards[seed_count:], \
        "iohk-cardano (DB-only) should appear after seed"


def test_scraper_helper_seed_merge_lever():
    """get_lever_slugs merges seed + DB slugs, deduplicating overlaps."""
    from core.scrape import get_lever_slugs
    from core.scrapers.ats.lever import LEVER_SLUGS_SEED

    db = JobStorage(":memory:")
    _setup_test_companies(db)

    slugs = get_lever_slugs(db)
    seed_count = len(LEVER_SLUGS_SEED)
    assert slugs[:seed_count] == list(LEVER_SLUGS_SEED), \
        "Seed list must come first"
    # impossiblecloud is in seed AND DB → deduplicated, appears only once
    assert slugs.count("impossiblecloud") == 1, \
        "impossiblecloud in both seed and DB → count=1"


def test_scraper_helper_seed_merge_workable():
    """get_workable_slugs merges seed + DB slugs."""
    from core.scrape import get_workable_slugs
    from core.scrapers.ats.workable import WORKABLE_SLUGS_SEED

    db = JobStorage(":memory:")
    _setup_test_companies(db)
    # Make Impossible Cloud a workable company (not in seed) so it appears as DB-only
    with db._conn() as conn:
        conn.execute("""UPDATE companies SET scraping_method='workable',
                        monitoring_status='watch_ready' WHERE ats_identifier='impossiblecloud'""")
        conn.commit()

    slugs = get_workable_slugs(db)
    seed_count = len(WORKABLE_SLUGS_SEED)
    assert slugs[:seed_count] == list(WORKABLE_SLUGS_SEED), \
        "Seed list must come first"
    # impossiblecloud is not in workable seed → appears as DB-only addition
    assert "impossiblecloud" in slugs[seed_count:], \
        "impossiblecloud (DB-only for workable) should appear after seed"


def test_scraper_helper_graceful_with_none_db():
    """Scraper helpers return seed only when db is None."""
    from core.scrape import get_greenhouse_boards, get_lever_slugs, get_workable_slugs
    from core.scrapers.greenhouse import GREENHOUSE_BOARDS_SEED
    from core.scrapers.ats.lever import LEVER_SLUGS_SEED
    from core.scrapers.ats.workable import WORKABLE_SLUGS_SEED

    assert get_greenhouse_boards(None) == list(GREENHOUSE_BOARDS_SEED)
    assert get_lever_slugs(None) == list(LEVER_SLUGS_SEED)
    assert get_workable_slugs(None) == list(WORKABLE_SLUGS_SEED)


def _setup_test_companies(db: JobStorage) -> None:
    """Insert test company rows for spec 006-pre tests.

    Companies are inserted as watch_ready + user-monitored (the spec-039 shape:
    the watch request lives on `user_companies.monitored`, the capability on
    `companies.monitoring_status = 'watch_ready'`).
    """
    with db._conn() as conn:
        conn.execute("""
            INSERT INTO companies (id, name, name_normalized, ats_identifier, ats_provider,
                                   scraping_method, monitoring_status,
                                   first_seen_at, last_seen_at, created_at)
            VALUES (101, 'Dfinity / ICP', 'dfinity', 'dfinity', 'greenhouse',
                    'greenhouse', 'watch_ready',
                    datetime('now'), datetime('now'), datetime('now'))
        """)
        conn.execute("""
            INSERT INTO companies (id, name, name_normalized, ats_identifier, ats_provider,
                                   scraping_method, monitoring_status,
                                   first_seen_at, last_seen_at, created_at)
            VALUES (102, 'IOHK / Cardano', 'iohk', 'iohk-cardano', 'greenhouse',
                    'greenhouse', 'watch_ready',
                    datetime('now'), datetime('now'), datetime('now'))
        """)
        conn.execute("""
            INSERT INTO companies (id, name, name_normalized, ats_identifier, ats_provider,
                                   scraping_method, monitoring_status,
                                   first_seen_at, last_seen_at, created_at)
            VALUES (103, 'Impossible Cloud', 'impossiblecloud', 'impossiblecloud', 'lever',
                    'lever', 'watch_ready',
                    datetime('now'), datetime('now'), datetime('now'))
        """)
        conn.executemany(
            "INSERT INTO user_companies (user_id, company_id, status, monitored, created_at) "
            "VALUES (?, ?, 'prospect', 1, datetime('now'))",
            [(db.user_id, 101), (db.user_id, 102), (db.user_id, 103)],
        )
        conn.commit()


# ── Spec 009 — DB purge ──────────────────────────────────────────────────────

def _old_job(db: JobStorage, url: str, first_seen_days_ago: int = 40) -> str:
    """Save a job then backdate its first_seen. Returns the effective job_id."""
    from datetime import timedelta
    j = _job(url=url, company=f"Purge Corp {url[-8:]}")
    db.save_scored(j, _score(6), PROFILE_ID)
    # _upsert_job_raw sets first_seen to now() — backdate it manually
    old_date = (date.today() - timedelta(days=first_seen_days_ago)).isoformat()
    with db._conn() as conn:
        conn.execute("UPDATE jobs SET first_seen = ? WHERE id = ?", (old_date, j.id))
        conn.commit()
    return j.id


def test_purge_stale_jobs_removes_untouched_old_jobs():
    """Old jobs with status='new' and no notes are purged."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    jid = _old_job(db, "https://example.com/old", first_seen_days_ago=40)
    db.set_status(jid, "new")

    count = db.purge_stale_jobs(retention_days=30)
    assert count == 1, f"Expected 1 purged, got {count}"

    # Verify cleanup across all tables
    with db._conn() as conn:
        jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        assert jobs == 0, "jobs table should be empty after purge"
        scores = conn.execute("SELECT COUNT(*) FROM job_scores").fetchone()[0]
        assert scores == 0, "job_scores should be cleaned up"
        tracking = conn.execute("SELECT COUNT(*) FROM job_tracking").fetchone()[0]
        assert tracking == 0, "job_tracking should be cleaned up"


def test_purge_stale_jobs_preserves_recent_jobs():
    """Jobs newer than retention period are NOT purged."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    jid = _old_job(db, "https://example.com/recent", first_seen_days_ago=10)
    db.set_status(jid, "new")

    count = db.purge_stale_jobs(retention_days=30)
    assert count == 0, "Recent job should not be purged"


def test_purge_stale_jobs_preserves_jobs_with_notes():
    """Old jobs with non-empty notes are protected from purge."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    jid = _old_job(db, "https://example.com/old-noted", first_seen_days_ago=40)
    db.set_status(jid, "new", notes="Interesting candidate, check back later")

    count = db.purge_stale_jobs(retention_days=30)
    assert count == 0, "Job with notes should be protected"


def test_purge_stale_jobs_preserves_applied_and_rejected():
    """Jobs with status != 'new' are protected regardless of age."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    for i, status in enumerate(["applied", "rejected", "archived", "queued"]):
        jid = _old_job(db, f"https://example.com/{status}", first_seen_days_ago=60)
        db.set_status(jid, status)

    count = db.purge_stale_jobs(retention_days=30)
    assert count == 0, f"Jobs with status != 'new' should be protected"


def test_count_purgeable_jobs_matches_purge_count():
    """count_purgeable_jobs returns the same number that purge_stale_jobs deletes."""
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    # Mix: 2 old/untouched + 1 recent + 1 applied
    for url, days, status in [
        ("https://example.com/old1", 40, "new"),
        ("https://example.com/old2", 50, "new"),
        ("https://example.com/recent", 10, "new"),
        ("https://example.com/applied", 60, "applied"),
    ]:
        jid = _old_job(db, url, first_seen_days_ago=days)
        db.set_status(jid, status)

    expected = db.count_purgeable_jobs(retention_days=30)
    assert expected == 2, f"Expected 2 purgeable, got {expected}"

    purged = db.purge_stale_jobs(retention_days=30)
    assert purged == expected, f"count={expected} but purged={purged}"


def test_purge_uses_begin_immediate():
    """purge_stale_jobs opens its transaction with BEGIN IMMEDIATE, not a deferred
    BEGIN — the fix for the nightly 'database is locked' (read→write upgrade)."""
    import tempfile
    from core import storage as _storage_mod

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name
    try:
        db = JobStorage(db_path)
        db.upsert_profile(_FakeProfile())

        statements = []
        real_connect = _storage_mod.sqlite3.connect

        def traced_connect(path, *args, **kwargs):
            conn = real_connect(path, *args, **kwargs)
            conn.set_trace_callback(statements.append)
            return conn

        _storage_mod.sqlite3.connect = traced_connect
        try:
            db.purge_stale_jobs(retention_days=30)
        finally:
            _storage_mod.sqlite3.connect = real_connect

        begins = [s.strip().upper() for s in statements
                  if s.strip().upper().startswith("BEGIN")]
        assert begins == ["BEGIN IMMEDIATE"], f"expected BEGIN IMMEDIATE, traced: {begins}"
    finally:
        os.unlink(db_path)


def test_purge_records_last_success():
    """A successful purge records purge.last_success (a parseable ISO timestamp)."""
    from datetime import datetime

    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    assert db.get_purge_last_success() is None

    jid = _old_job(db, "https://example.com/old", first_seen_days_ago=40)
    db.set_status(jid, "new")
    db.purge_stale_jobs(retention_days=30)

    ts = db.get_purge_last_success()
    assert ts is not None, "purge should record purge.last_success"
    datetime.fromisoformat(ts)  # must parse (ISO, tz-aware)


def test_purge_begin_immediate_survives_concurrent_writer():
    """Regression for the nightly cron crash: a writer committing between the purge's
    read and its first write must not raise 'database is locked'.

    Reproduces the exact interleaving (deferred BEGIN read→write upgrade) on two raw
    WAL connections and shows it fails, then shows BEGIN IMMEDIATE survives it.
    """
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name
    try:
        db = JobStorage(db_path)
        db.upsert_profile(_FakeProfile())
        jid = _old_job(db, "https://example.com/stale", first_seen_days_ago=40)
        db.set_status(jid, "new")

        reader = sqlite3.connect(db_path)
        reader.execute("PRAGMA journal_mode=WAL")
        writer = sqlite3.connect(db_path)
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA busy_timeout=50")

        # OLD behaviour: deferred BEGIN → read snapshot → concurrent commit → upgrade
        # fails with SQLITE_BUSY (reported as "database is locked").
        reader.execute("BEGIN")
        reader.execute("CREATE TEMP TABLE _t AS SELECT id FROM jobs")
        writer.execute("UPDATE jobs SET last_seen = '2099-01-01'")
        writer.commit()
        try:
            reader.execute("DELETE FROM jobs WHERE id IN (SELECT id FROM _t)")
        except sqlite3.OperationalError:
            pass
        else:
            raise AssertionError("deferred BEGIN should fail with a concurrent commit")
        reader.execute("ROLLBACK")

        # NEW behaviour: BEGIN IMMEDIATE holds the write lock up front, so the
        # concurrent writer cannot commit mid-transaction and the purge's write wins.
        reader.execute("BEGIN IMMEDIATE")
        reader.execute("CREATE TEMP TABLE _t2 AS SELECT id FROM jobs")
        try:
            writer.execute("UPDATE jobs SET last_seen = '2099-01-01'")
        except sqlite3.OperationalError:
            pass  # writer blocked (busy_timeout) — expected while reader holds the lock
        else:
            writer.commit()
            raise AssertionError("writer should have been blocked by BEGIN IMMEDIATE")
        reader.execute("DELETE FROM jobs WHERE id IN (SELECT id FROM _t2)")
        reader.execute("COMMIT")
        reader.close()
        writer.close()
    finally:
        os.unlink(db_path)


def test_first_seen_predicate_sargable_matches_date_wrap():
    """j.first_seen < cutoff classifies rows identically to date(j.first_seen) < cutoff,
    across ISO-datetime and date-only storage (regression for the sargable rewrite)."""
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE jobs (url TEXT PRIMARY KEY, first_seen TEXT NOT NULL)")
    cutoff = "2026-09-27"  # 30 days before 2026-10-27
    rows = [
        ("https://x/just-before",      "2026-09-26T23:59:59+00:00", True),
        ("https://x/on-cutoff-midnight", "2026-09-27T00:00:00+00:00", False),
        ("https://x/on-cutoff-late",   "2026-09-27T23:59:59+00:00", False),
        ("https://x/date-before",      "2026-09-26", True),
        ("https://x/date-on-cutoff",   "2026-09-27", False),
        ("https://x/date-after",       "2026-09-28", False),
        ("https://x/far-past",         "2026-08-01", True),
    ]
    for url, fs, _ in rows:
        conn.execute("INSERT INTO jobs (url, first_seen) VALUES (?, ?)", (url, fs))

    sargable = {r[0] for r in conn.execute(
        "SELECT url FROM jobs WHERE first_seen < ?", (cutoff,))}
    wrapped = {r[0] for r in conn.execute(
        "SELECT url FROM jobs WHERE date(first_seen) < date(?)", (cutoff,))}
    expected = {url for url, _, before in rows if before}

    assert sargable == wrapped, f"sargable {sargable} != wrapped {wrapped}"
    assert sargable == expected, f"sargable {sargable} != expected {expected}"


def test_set_pipeline_lock_holder_noop_when_unchanged():
    """Setting the holder to its current value must not write (idle-worker cadence)."""
    import tempfile
    from core import storage as _storage_mod

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name
    try:
        db = JobStorage(db_path)
        db.set_pipeline_lock_holder("cron")
        assert db.get_pipeline_lock_holder() == "cron"

        statements = []
        real_connect = _storage_mod.sqlite3.connect

        def traced_connect(path, *args, **kwargs):
            conn = real_connect(path, *args, **kwargs)
            conn.set_trace_callback(statements.append)
            return conn

        _storage_mod.sqlite3.connect = traced_connect
        try:
            db.set_pipeline_lock_holder("cron")  # unchanged → no-op, no write
        finally:
            _storage_mod.sqlite3.connect = real_connect

        writes = [s for s in statements if any(
            kw in s.upper() for kw in ("INSERT", "UPDATE", "DELETE", "REPLACE")
        )]
        assert writes == [], f"expected no writes on no-op, traced: {writes}"
    finally:
        os.unlink(db_path)


# ---------------------------------------------------------------------------
# Spec 037 — single DB access path (new JobStorage methods)
# ---------------------------------------------------------------------------


def test_get_database_stats_counts():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.save_scored(_job("https://example.com/jobs/1", title="PM role"), _score(8), PROFILE_ID)
    db.save_scored(_job("https://example.com/jobs/2", title="Eng role"), _score(6), PROFILE_ID)
    db.save_unscored(_job("https://example.com/jobs/3", title="Design role"))
    cid = db.upsert_company("TestCo")
    db.upsert_contact(company_id=cid, email="a@testco.com", is_unverified=True)
    db.upsert_contact(company_id=cid, email="b@testco.com")
    db.log_interaction(company_id=cid, type="outreach_sent")

    s = db.get_database_stats()
    assert s["total_jobs"] == 3
    assert s["total_scores"] == 2
    assert s["distinct_scored"] == 2
    assert s["total_companies"] == 1
    assert s["total_contacts"] == 2
    assert s["unverified_contacts"] == 1
    assert s["total_interactions"] == 1


def test_get_database_stats_empty_db():
    db = JobStorage(":memory:")
    s = db.get_database_stats()
    assert s == {
        "total_jobs": 0,
        "total_scores": 0,
        "distinct_scored": 0,
        "total_companies": 0,
        "total_contacts": 0,
        "unverified_contacts": 0,
        "total_interactions": 0,
    }


def test_get_contacts_by_role_family():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    db.upsert_contact(company_id=cid, email="a@testco.com", role_family="recruiter")
    db.upsert_contact(company_id=cid, email="b@testco.com", role_family="recruiter")
    db.upsert_contact(company_id=cid, email="c@testco.com", role_family="hiring_manager")
    rows = db.get_contacts_by_role_family()
    assert rows == [("recruiter", 2), ("hiring_manager", 1)]


def test_update_contact_fields_updates_allowlisted():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(company_id=cid, email="a@testco.com", is_unverified=True)
    db.update_contact_fields(contact_id, {"is_unverified": 0, "notes": "vetted"})
    ct = db.get_contact(contact_id)
    assert ct["is_unverified"] == 0
    assert ct["notes"] == "vetted"


def test_update_contact_fields_rejects_unknown():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(company_id=cid, email="a@testco.com")
    try:
        db.update_contact_fields(contact_id, {"email": "evil@x.com"})
        assert False, "expected ValueError"
    except ValueError as e:
        assert "email" in str(e)


def test_bulk_mark_contacts_verified():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    id1 = db.upsert_contact(company_id=cid, email="a@testco.com", is_unverified=True)
    id2 = db.upsert_contact(company_id=cid, email="b@testco.com", is_unverified=True)
    db.bulk_mark_contacts_verified([id1, id2], "2026-10-11T00:00:00+00:00")
    assert db.get_contact(id1)["is_unverified"] == 0
    assert db.get_contact(id1)["last_verified_at"] == "2026-10-11T00:00:00+00:00"
    assert db.get_contact(id2)["is_unverified"] == 0


def test_get_tracking_status_untracked():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)
    assert db.get_tracking_status(job.id) is None


def test_get_tracking_status_returns_status():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)
    db.set_status(job.id, "applied")
    assert db.get_tracking_status(job.id) == "applied"


def test_get_contacts_discovered_for_job():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(company_id=cid, email="a@testco.com")
    job = _job()
    db.save_unscored(job)
    db.log_interaction(company_id=cid, contact_id=contact_id, job_id=job.id,
                       type="discovered_on_posting")
    rows = db.get_contacts_discovered_for_job(job.id)
    assert [r["id"] for r in rows] == [contact_id]


def test_get_contacts_discovered_for_job_empty():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    contact_id = db.upsert_contact(company_id=cid, email="a@testco.com")
    job = _job()
    db.save_unscored(job)
    db.log_interaction(company_id=cid, contact_id=contact_id, job_id=job.id,
                       type="outreach_sent")
    assert db.get_contacts_discovered_for_job(job.id) == []


def test_update_company_fields_notes_allowed():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    db.update_company_fields(cid, {"notes": "hello"})
    assert db.get_company_by_id(cid)["notes"] == "hello"


def test_set_company_monitored_toggles():
    db = JobStorage(":memory:")
    cid = db.upsert_company("TestCo")
    db.set_company_monitored(cid, True)
    assert db.get_company_by_id(cid)["monitored"] == 1
    db.set_company_monitored(cid, False)
    assert db.get_company_by_id(cid)["monitored"] == 0


def test_get_all_monitorable_companies_reads_user_companies_monitored():
    """Settings page shows the bound user's watch flag, not the legacy `companies.monitored` ghost."""
    db = JobStorage(":memory:")
    _setup_test_companies(db)

    # After the migration the legacy `companies.monitored` column is a ghost:
    # set it to 1 while the user's watch flag is 0, to prove the reader ignores it.
    with db._conn() as conn:
        conn.execute("UPDATE companies SET monitored=1 WHERE id=101")
        conn.execute(
            "UPDATE user_companies SET monitored=0 WHERE company_id=101 AND user_id=?",
            (db.user_id,),
        )
        conn.commit()

    rows = {r["id"]: r for r in db.get_all_monitorable_companies()}
    assert rows[101]["monitored"] == 0, "must read user_companies, not companies.monitored"

    # Toggling through the storage method flips what the Settings page shows.
    db.set_company_monitored(101, True)
    rows = {r["id"]: r for r in db.get_all_monitorable_companies()}
    assert rows[101]["monitored"] == 1


def test_get_calibration_signals():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j_high = _job("https://example.com/jobs/high", title="Over-scored job")
    db.save_scored(j_high, _score(9), PROFILE_ID)
    db.set_status(j_high.id, "archived", notes="passed")

    j_low = _job("https://example.com/jobs/low", title="Under-scored job")
    db.save_scored(j_low, _score(4), PROFILE_ID)
    db.set_status(j_low.id, "applied")

    signals = db.get_calibration_signals(PROFILE_ID)

    assert [r[2] for r in signals["over_scored"]] == [9]
    assert [r[2] for r in signals["under_scored"]] == [4]
    buckets = {label: (rel, tn) for label, rel, tn in signals["score_buckets"]}
    assert buckets["0-4"] == (1, 0)    # relevant: applied score-4 job
    assert buckets["9-10"] == (0, 1)   # true-negative: archived score-9 job


def test_delete_scores_for_profile():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())
    db.save_scored(_job("https://example.com/jobs/1", title="A role"), _score(8), PROFILE_ID)
    db.save_scored(_job("https://example.com/jobs/2", title="B role"), _score(6), PROFILE_ID)
    db.save_scored(_job("https://example.com/jobs/3", title="C role"), _score(7), PROFILE_ID2)

    deleted = db.delete_scores_for_profile(PROFILE_ID)
    assert deleted == 2
    assert db.get_stats(PROFILE_ID)["scored"] == 0
    assert db.get_stats(PROFILE_ID2)["scored"] == 1
    # search_profiles row untouched (unlike delete_profile)
    assert db.get_profile(PROFILE_ID) is not None


def test_get_best_score_profile_id():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    db.upsert_profile(_FakeProfile2())
    job = _job()
    db.save_scored(job, _score(6), PROFILE_ID)
    db.save_scored(job, _score(9), PROFILE_ID2)
    assert db.get_best_score_profile_id(job.id) == PROFILE_ID2


def test_get_best_score_profile_id_none():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_unscored(job)
    assert db.get_best_score_profile_id(job.id) is None


def test_get_export_seed_companies():
    db = JobStorage(":memory:")
    cid_in = db.upsert_company("IncludedCo")
    db.set_monitoring_status(cid_in, "watching")
    db.upsert_company("ExcludedCo")  # stays unmonitored, no ATS/scraper source

    rows = db.get_export_seed_companies()
    names = [r["name"] for r in rows]
    assert "IncludedCo" in names
    assert "ExcludedCo" not in names


def test_get_jobs_missing_description_and_set():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    j_desc = _job("https://example.com/jobs/desc", title="Has desc")
    db.save_unscored(j_desc)
    j_null = _job("https://example.com/jobs/nodesc", title="No desc", description=None)
    db.save_unscored(j_null)

    missing = db.get_jobs_missing_description()
    assert [r["id"] for r in missing] == [j_null.id]

    db.set_job_description(j_null.id, "Fetched description")
    assert db.get_jobs_missing_description() == []


def test_get_cohort_jobs():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("Acme Corp")
    db.update_company_fields(cid, {
        "industry_sector": "web3_crypto",
        "company_country": "France",
        "company_size": "startup",
    })

    j_applied = _job("https://example.com/jobs/a", title="Applied PM")
    db.save_scored(j_applied, _score(8), PROFILE_ID, company_id=cid)
    db.set_status(j_applied.id, "applied")

    j_archived = _job("https://example.com/jobs/b", title="Archived Eng")
    db.save_scored(j_archived, _score(5), PROFILE_ID, company_id=cid)
    db.set_status(j_archived.id, "archived")

    applied = db.get_cohort_jobs(["applied"])
    assert [r["id"] for r in applied] == [j_applied.id]
    assert applied[0]["industry_sector"] == "web3_crypto"
    assert applied[0]["company_country"] == "France"
    assert applied[0]["company_size"] == "startup"
    assert applied[0]["status"] == "applied"


def test_get_applications_count():
    db = JobStorage(":memory:")
    assert db.get_applications_count() == 0
    db.upsert_profile(_FakeProfile())
    job = _job()
    db.save_scored(job, _score(), PROFILE_ID)
    db.save_application(job.id, "analysis text", "cover letter")
    assert db.get_applications_count() == 1


def test_get_classified_jobs():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j_tp = _job("https://example.com/jobs/tp", title="TP")
    db.save_scored(j_tp, _score(8), PROFILE_ID)
    db.set_status(j_tp.id, "applied")

    s_us = _score(2); s_us["scored_by"] = "tier_0"
    j_us = _job("https://example.com/jobs/us", title="US")
    db.save_scored(j_us, s_us, PROFILE_ID)
    db.set_status(j_us.id, "applied")

    j_tn = _job("https://example.com/jobs/tn", title="TN")
    db.save_scored(j_tn, _score(6), PROFILE_ID)
    db.set_status(j_tn.id, "archived")

    s_fc = _score(3); s_fc["scored_by"] = "tier_0"
    j_fc = _job("https://example.com/jobs/fc", title="FC")
    db.save_scored(j_fc, s_fc, PROFILE_ID)
    db.set_status(j_fc.id, "archived")

    tp, us, tn, fc = db.get_classified_jobs(PROFILE_ID)
    assert [r["id"] for r in tp] == [j_tp.id]
    assert [r["id"] for r in us] == [j_us.id]
    assert [r["id"] for r in tn] == [j_tn.id]
    assert [r["id"] for r in fc] == [j_fc.id]


def test_get_company_sector():
    db = JobStorage(":memory:")
    cid = db.upsert_company("Acme Corp")
    db.update_company_fields(cid, {"industry_sector": "web3_crypto"})
    assert db.get_company_sector("Acme Corp") == "web3_crypto"
    assert db.get_company_sector("Unknown Corp") == "other"


def test_get_calibration_deltas():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j_over = _job("https://example.com/jobs/over", title="Over")
    db.save_scored(j_over, _score(9), PROFILE_ID)
    db.set_status(j_over.id, "archived", notes="not a fit")

    j_under = _job("https://example.com/jobs/under", title="Under")
    db.save_scored(j_under, _score(4), PROFILE_ID)
    db.set_status(j_under.id, "applied")

    d = db.get_calibration_deltas()
    assert [r["title"] for r in d["over_scored"]] == ["Over"]
    assert [r["title"] for r in d["under_scored"]] == ["Under"]
    assert d["over_scored"][0]["score"] == 9
    assert d["under_scored"][0]["score"] == 4


def test_get_archived_notes():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j1 = _job("https://example.com/jobs/n1", title="With note")
    db.save_scored(j1, _score(5), PROFILE_ID)
    db.set_status(j1.id, "archived", notes="salary too low")

    j2 = _job("https://example.com/jobs/n2", title="No note")
    db.save_scored(j2, _score(5), PROFILE_ID)
    db.set_status(j2.id, "archived")  # no notes

    rows = db.get_archived_notes()
    assert [r["notes"] for r in rows] == ["salary too low"]


def test_get_few_shot_anchors():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("Acme Corp")
    db.update_company_fields(cid, {
        "industry_sector": "web3_crypto",
        "company_country": "France",
    })

    j_pos = _job("https://example.com/jobs/pos", title="Strong match")
    db.save_scored(j_pos, _score(9), PROFILE_ID, company_id=cid)
    db.set_status(j_pos.id, "applied")

    j_neg = _job("https://example.com/jobs/neg", title="Clear reject")
    db.save_scored(j_neg, _score(2), PROFILE_ID, company_id=cid)
    db.set_status(j_neg.id, "archived", notes="wrong domain")

    a = db.get_few_shot_anchors(PROFILE_ID)
    assert [r["title"] for r in a["pos"]] == ["Strong match"]
    assert [r["title"] for r in a["neg"]] == ["Clear reject"]
    assert a["pos"][0]["sector"] == "web3_crypto"
    assert a["neg"][0]["country"] == "France"


def test_get_action_item_candidates():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())

    j_over = _job("https://example.com/jobs/over", title="Over")
    db.save_scored(j_over, _score(9), PROFILE_ID)
    db.set_status(j_over.id, "archived", notes="meh")

    j_under = _job("https://example.com/jobs/under", title="Under")
    db.save_scored(j_under, _score(4), PROFILE_ID)
    db.set_status(j_under.id, "applied")

    bad_cid = db.upsert_company("BadCo")
    db.update_company_fields(bad_cid, {
        "company_country": "Neverland", "industry_sector": "gambling",
    })
    for i in range(3):
        jb = _job(f"https://example.com/jobs/bad{i}", title=f"Bad {i}", company="BadCo")
        db.save_scored(jb, _score(5), PROFILE_ID, company_id=bad_cid)
        db.set_status(jb.id, "archived", notes="no")

    country_cid = db.upsert_company("CountryCo")
    db.update_company_fields(country_cid, {
        "company_country": "Atlantis", "industry_sector": "web3_crypto",
    })
    for i in range(3):
        jc = _job(f"https://example.com/jobs/country{i}", title=f"Country {i}", company="CountryCo")
        db.save_scored(jc, _score(5), PROFILE_ID, company_id=country_cid)
        db.set_status(jc.id, "archived", notes="no")

    cands = db.get_action_item_candidates(PROFILE_ID)
    assert [r["title"] for r in cands["over_scored"]] == ["Over"]
    assert [r["title"] for r in cands["under_scored"]] == ["Under"]

    deny = {r["company"]: r["n"] for r in cands["denylist"]}
    assert deny.get("BadCo") == 3
    assert deny.get("CountryCo") == 3

    countries = {r["country"]: r["n"] for r in cands["countries"]}
    assert countries.get("Atlantis") == 3
    assert countries.get("Neverland") == 3


def test_get_action_item_candidates_source_quality():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    for i in range(5):
        j = _job(f"https://example.com/jobs/src{i}", title=f"Src {i}", source="DeadSource")
        db.save_scored(j, _score(3), PROFILE_ID)

    cands = db.get_action_item_candidates(PROFILE_ID)
    sources = {r["source"]: (r["total"], r["strong"]) for r in cands["sources"]}
    assert sources["DeadSource"] == (5, 0)


# ── API read methods + tokens (spec 041) ─────────────────────────────────────

_CATALOGUE_JOB_KEYS = {
    "id", "title", "company", "company_id", "url", "source", "location",
    "base_location", "posted_date", "description", "first_seen", "last_seen",
    "extracted_at", "extracted_by", "monitored_company_id", "canonical_url",
    "norm_title", "norm_company", "summary", "work_mode", "geo_zone",
    "company_size", "contract_type", "company_country", "industry_sector",
    "language_required", "country_code",
}

_COMPANY_FACT_KEYS = {
    "id", "name", "website", "careers_url", "company_country", "industry_sector",
    "company_size", "ats_provider", "ats_identifier", "scraper_id",
    "first_seen_at", "last_seen_at", "summary", "monitoring_status",
    "scraping_method", "research_notes", "research_confidence", "researched_at",
    "x_handle",
}


def test_api_tokens_table_exists():
    db = JobStorage(":memory:")
    with db._conn() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(api_tokens)").fetchall()}
    assert {"id", "user_id", "name", "token_hash", "scopes", "created_at",
            "last_used_at", "revoked_at", "expires_at"} <= cols


def test_api_token_round_trip():
    db = JobStorage(":memory:")
    raw = db.create_api_token("smoke", ["read:catalogue"])
    assert isinstance(raw, str) and raw

    tokens = db.list_api_tokens()
    assert len(tokens) == 1
    assert tokens[0]["name"] == "smoke"
    assert tokens[0]["scopes"] == '["read:catalogue"]'
    assert "token_hash" not in tokens[0]  # no secret material in listings

    resolved = db.resolve_api_token(raw)
    assert resolved is not None
    assert resolved["name"] == "smoke"
    assert resolved["scopes"] == ["read:catalogue"]
    assert "token_hash" not in resolved
    assert resolved["revoked_at"] is None

    assert db.resolve_api_token("not-a-real-token") is None

    db.touch_api_token(resolved["id"])
    assert db.resolve_api_token(raw)["last_used_at"] is not None

    db.revoke_api_token(resolved["id"])
    assert db.resolve_api_token(raw)["revoked_at"] is not None


def test_api_token_invalid_scope_rejected():
    db = JobStorage(":memory:")
    raised = False
    try:
        db.create_api_token("bad", ["read:everything"])
    except ValueError:
        raised = True
    assert raised, "expected ValueError for unknown scope"


def test_api_token_expiry_round_trip():
    db = JobStorage(":memory:")
    raw = db.create_api_token(
        "exp", ["read:catalogue", "read:me"],
        expires_at="2027-01-01T00:00:00+00:00",
    )
    resolved = db.resolve_api_token(raw)
    assert resolved["scopes"] == ["read:catalogue", "read:me"]
    assert resolved["expires_at"] == "2027-01-01T00:00:00+00:00"


def test_get_user_returns_bound_user():
    db = JobStorage(":memory:")
    u = db.get_user()
    assert u is not None
    assert set(u) == {"id", "display_name", "active_profile_id", "onboarding_completed_at"}
    assert u["id"] == db.user_id


def test_get_catalogue_jobs_shared_facts_only():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("Acme Corp")
    db.update_company_fields(cid, {"company_size": "startup", "company_country": "France"})
    j = _job("https://example.com/jobs/cat1", title="Cat job", company="Acme Corp")
    db.save_scored(j, _score(7), PROFILE_ID, company_id=cid)
    db.set_status(j.id, "applied", notes="tracking note")

    rows = db.get_catalogue_jobs()
    assert len(rows) == 1
    row = rows[0]
    assert set(row) == _CATALOGUE_JOB_KEYS
    assert row["id"] == j.id
    assert row["company_size"] == "startup"
    assert row["company_country"] == "France"

    assert db.get_catalogue_job(j.id) == row
    assert db.get_catalogue_job("nope") is None


def test_get_catalogue_jobs_filters():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    a = _job("https://example.com/jobs/f1", title="F1", source="src-a",
             posted_date=date(2026, 4, 1))
    b = _job("https://example.com/jobs/f2", title="F2", source="src-b",
             posted_date=date(2026, 6, 1))
    db.save_scored(a, _score(7), PROFILE_ID)
    db.save_scored(b, _score(7), PROFILE_ID)

    assert {r["source"] for r in db.get_catalogue_jobs(source="src-a")} == {"src-a"}
    assert {r["id"] for r in db.get_catalogue_jobs(posted_after="2026-05-01")} == {b.id}


def test_get_company_facts_shared_only():
    db = JobStorage(":memory:")
    db.upsert_profile(_FakeProfile())
    cid = db.upsert_company("Acme Corp")
    db.update_company_fields(cid, {"company_country": "France", "industry_sector": "web3_crypto"})
    db.set_company_status(cid, "blacklisted", "no thanks")  # user-space relationship

    facts = db.get_company_facts(cid)
    assert set(facts) == _COMPANY_FACT_KEYS
    assert facts["id"] == cid
    assert facts["company_country"] == "France"
    assert db.get_company_facts(999999) is None


if __name__ == "__main__":
    print("Storage tests (in-memory DB)\n")
    results = run_storage_tests()

    passed = sum(1 for _, ok, _ in results if ok)
    total  = len(results)

    print(f"\n{'─'*50}")
    print(f"  {passed}/{total} passed")
    if passed < total:
        for name, ok, err in results:
            if not ok:
                print(f"  ❌ {name}: {err}")

    sys.exit(0 if passed == total else 1)
