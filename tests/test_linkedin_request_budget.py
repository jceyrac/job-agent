"""Spec 051 C2 / 057 (CTO): the request budget is asserted, not just documented.

A simulated run counts the HTTP requests the scraper would make (one listing page
per call, description pages, repeats) and fails above 29 listing + 60 descriptions
+ 8 refusal repeats.
"""
from __future__ import annotations

import random

from core.models import JobFilter
from core.scrapers.boards import linkedin as li
from core.scrapers.boards._linkedin_detail import DetailResult
from tests._linkedin_fakes import REFUSAL, listing_df, pair

LISTING_CEILING = 29
DESCRIPTION_BUDGET = 60
REFUSAL_REPEATS = 8


class Meter:
    def __init__(self, monkeypatch, unknown_total, refuse_listing_first=(), refuse_detail_first=()):
        self.listing_requests = 0
        self.detail_requests = 0
        self.unknown_total = unknown_total
        self._refuse_listing = set(refuse_listing_first)
        self._refuse_detail = set(refuse_detail_first)
        self._seen_listing: set = set()
        self._seen_detail: set = set()
        first = pair(li.LINKEDIN_SEARCHES[0])

        def fake_scrape(timeout, **kw):
            key = (kw["search_term"], kw["location"], kw["offset"])
            assert kw["results_wanted"] == 10                 # one jobspy page per call
            self.listing_requests += 1
            if key in self._refuse_listing and key not in self._seen_listing:
                self._seen_listing.add(key)
                return listing_df([], error=REFUSAL)
            return listing_df(range(1, unknown_total + 1)) if key == (*first, 0) else listing_df([])

        def fetcher(job_id):
            self.detail_requests += 1
            if job_id in self._refuse_detail and job_id not in self._seen_detail:
                self._seen_detail.add(job_id)
                return DetailResult("refused", None, 429, REFUSAL)
            return DetailResult("ok", f"## Body {job_id}", 200)

        monkeypatch.setattr(li, "scrape_with_timeout", fake_scrape)
        self.scraper = li.LinkedInScraper(sleep=lambda d: None, rng=random.Random(1), detail_fetcher=fetcher,
                                          clock=lambda: 0.0)

    def run(self):
        return self.scraper.fetch(JobFilter(titles=[]))


def test_steady_state_run_stays_inside_the_budget(monkeypatch):
    m = Meter(monkeypatch, unknown_total=30)
    m.run()
    assert m.listing_requests == LISTING_CEILING        # 29 calls, one page each
    assert m.detail_requests == 30
    assert m.scraper.run_report["requests"] == m.listing_requests + m.detail_requests


def test_run_with_refusal_repeats_stays_inside_the_budget(monkeypatch):
    searches = li.LINKEDIN_SEARCHES
    m = Meter(monkeypatch, unknown_total=40,
              refuse_listing_first={searches[2], searches[9]},
              refuse_detail_first={"4000000007"})
    m.run()
    total = m.listing_requests + m.detail_requests
    assert total <= LISTING_CEILING + 40 + 3, total
    assert m.scraper.run_report["outcome"] == "completed"
    assert m.scraper.run_report["retries"] == 3


def test_catch_up_run_is_capped_at_60_descriptions(monkeypatch):
    m = Meter(monkeypatch, unknown_total=400)
    m.run()
    assert m.detail_requests == DESCRIPTION_BUDGET
    assert m.listing_requests + m.detail_requests <= LISTING_CEILING + DESCRIPTION_BUDGET


def test_worst_case_never_exceeds_the_budget(monkeypatch):
    """Every allowed repeat is used (7 repeats, the 8th refusal ends the run): still <= 29 + 60 + 8."""
    searches = li.LINKEDIN_SEARCHES
    m = Meter(monkeypatch, unknown_total=100,
              refuse_listing_first={searches[i] for i in (2, 3, 4, 5, 6, 9, 10)})
    m.run()
    rep = m.scraper.run_report
    assert rep["retries"] <= REFUSAL_REPEATS and rep["refusals"] <= li.MAX_REFUSALS_PER_RUN
    assert m.listing_requests + m.detail_requests <= LISTING_CEILING + DESCRIPTION_BUDGET + REFUSAL_REPEATS
