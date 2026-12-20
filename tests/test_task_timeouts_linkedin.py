"""Spec 057 FR-008: the pipeline timeouts must leave room for a slow LinkedIn phase."""
from core.scrapers.boards.linkedin import LINKEDIN_BUDGET_SECONDS
from core.tasks import CRON_LOCK_WAIT_SECONDS, TASK_TIMEOUTS


def test_worker_scrape_timeout_fits_linkedin_plus_the_other_sources():
    assert TASK_TIMEOUTS["scrape"] >= LINKEDIN_BUDGET_SECONDS + 3600
    assert TASK_TIMEOUTS["scrape"] == 7200


def test_other_pipeline_timeouts_are_unchanged():
    assert TASK_TIMEOUTS["scrape_monitored"] == 45 * 60
    assert TASK_TIMEOUTS["extract"] == 45 * 60 and TASK_TIMEOUTS["score"] == 60 * 60
    assert CRON_LOCK_WAIT_SECONDS == 300
