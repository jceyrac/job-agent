"""Spec 051 C2 (CTO): the request budget is asserted, not just documented.

A simulated run counts the HTTP requests the scraper would make (listing pages,
description pages, repeats) and fails above 54 listing + N descriptions + 3 retries.
"""
from __future__ import annotations

import random

from core.models import JobFilter
from core.scrapers.boards import linkedin as li
from core.scrapers.boards._linkedin_detail import DetailResult
from tests._linkedin_fakes import REFUSAL, listing_df

LISTING_CEILING = 54


def _pages(results_wanted):
    return -(-results_wanted // 10)          # jobspy: 10 results per page


class Meter:
    def __init__(self, monkeypatch, unknown_total, refuse_listing_first=(), refuse_detail_first=()):
        self.listing_requests = 0
        self.detail_requests = 0
        self.unknown_total = unknown_total
        self._refuse_listing = set(refuse_listing_first)
        self._refuse_detail = set(refuse_detail_first)
        self._seen_listing: set = set()
        self._seen_detail: set = set()
        first = li.LINKEDIN_SEARCHES[0]

        def fake_scrape(timeout, **kw):
            key = (kw["search_term"], kw["location"])
            if key in self._refuse_listing and key not in self._seen_listing:
                self._seen_listing.add(key)
                self.listing_requests += 1                       # refused on the first page
                return listing_df([], error=REFUSAL)
            self.listing_requests += _pages(kw["results_wanted"])
            return listing_df(range(1, unknown_total + 1)) if key == first else listing_df([])

        def fetcher(job_id):
            self.detail_requests += 1
            if job_id in self._refuse_detail and job_id not in self._seen_detail:
                self._seen_detail.add(job_id)
                return DetailResult("refused", None, 429, REFUSAL)
            return DetailResult("ok", f"## Body {job_id}", 200)

        monkeypatch.setattr(li, "scrape_with_timeout", fake_scrape)
        self.scraper = li.LinkedInScraper(sleep=lambda d: None, rng=random.Random(1), detail_fetcher=fetcher)

    def run(self):
        return self.scraper.fetch(JobFilter(titles=[]))


def test_steady_state_run_stays_inside_the_budget(monkeypatch):
    m = Meter(monkeypatch, unknown_total=30)
    m.run()
    assert m.listing_requests == LISTING_CEILING        # 4 x (3 + 5x2) + 2
    assert m.detail_requests == 30
    assert m.listing_requests + m.detail_requests <= LISTING_CEILING + 30


def test_run_with_three_retries_stays_inside_the_budget(monkeypatch):
    searches = li.LINKEDIN_SEARCHES
    m = Meter(monkeypatch, unknown_total=40,
              refuse_listing_first={searches[2], searches[9]},
              refuse_detail_first={"4000000007"})
    m.run()
    retries = 3
    total = m.listing_requests + m.detail_requests
    assert total <= LISTING_CEILING + 40 + retries, total
    assert m.scraper.run_report["outcome"] == "completed"


def test_catch_up_run_is_capped_at_150_descriptions(monkeypatch):
    m = Meter(monkeypatch, unknown_total=400)
    m.run()
    assert m.detail_requests == 150
    assert m.listing_requests + m.detail_requests <= LISTING_CEILING + 150


def test_worst_case_never_exceeds_the_budget(monkeypatch):
    """Every possible repeat is used: still <= 54 + N + 3."""
    searches = li.LINKEDIN_SEARCHES
    m = Meter(monkeypatch, unknown_total=20,
              refuse_listing_first={searches[1], searches[4], searches[6], searches[8]},
              refuse_detail_first={"4000000002"})
    m.run()
    assert m.scraper._retries_used <= 3
    assert m.listing_requests + m.detail_requests <= LISTING_CEILING + 20 + 3
