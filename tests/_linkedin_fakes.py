"""Fakes shared by the spec-051/057 LinkedIn tests: no network, injected clock/RNG.

`Harness` records an ordered `events` list (listing calls, detail fetches and
sleeps) so tests can assert pacing and that nothing happens after a stop.
"""
from __future__ import annotations

import random
from datetime import date

import pandas as pd

from core.scrapers.boards import linkedin as mod
from core.scrapers.boards._linkedin_detail import DetailResult

REFUSAL = "response status code 429 (blocked: use a proxy)"


def jid(n: int) -> str:
    return str(4_000_000_000 + n)


def url(n: int) -> str:
    return f"https://www.linkedin.com/jobs/view/{jid(n)}"


def listing_df(ns, *, error: str | None = None):
    rows = [{
        "job_url": url(n), "title": f"Product Manager {n}", "company": f"Co{n}",
        "location": "Zurich, Zurich, Switzerland", "description": float("nan"),
        "date_posted": date.today(), "is_remote": False,
    } for n in ns]
    df = pd.DataFrame(rows, columns=["job_url", "title", "company", "location",
                                     "description", "date_posted", "is_remote"])
    df.attrs = {"errors": {"linkedin": error} if error else {}, "warnings": {}}
    return df


class Harness:
    """Builds a LinkedInScraper wired to fakes.

    `listing(term, location, call_no) -> DataFrame | None` (None = timeout);
    `detail(job_id, call_no) -> DetailResult`.
    """

    def __init__(self, monkeypatch, listing, detail=None, known_urls=None, seed=7, **scraper_kwargs):
        self.events: list[tuple] = []
        self.listing_calls: list[dict] = []
        self.detail_calls: list[str] = []
        self._n_list: dict[tuple, int] = {}
        self._n_detail: dict[str, int] = {}
        self._listing, self._detail = listing, detail
        self.now = 0.0          # fake monotonic clock, advanced by every sleep

        def fake_scrape(timeout, **kw):
            key = (kw["search_term"], kw["location"], kw.get("offset", 0))
            self._n_list[key] = self._n_list.get(key, 0) + 1
            self.listing_calls.append(kw)
            self.events.append(("list", kw["search_term"], kw["location"], kw.get("results_wanted"), kw.get("offset", 0)))
            return self._listing(kw["search_term"], kw["location"], self._n_list[key])

        monkeypatch.setattr(mod, "scrape_with_timeout", fake_scrape)

        def fetcher(job_id):
            self._n_detail[job_id] = self._n_detail.get(job_id, 0) + 1
            self.detail_calls.append(job_id)
            self.events.append(("detail", job_id))
            return self._detail(job_id, self._n_detail[job_id])

        def sleep(d):
            self.now += d
            self.events.append(("sleep", d))

        self.scraper = mod.LinkedInScraper(
            known_urls=known_urls, sleep=sleep, rng=random.Random(seed),
            detail_fetcher=fetcher, clock=lambda: self.now, **scraper_kwargs)

    def run(self):
        from core.models import JobFilter
        return self.scraper.fetch(JobFilter(titles=["ignored"]))

    # helpers -----------------------------------------------------------
    def sleeps_before(self, kind):
        """Durations of the sleep that immediately precedes each `kind` event."""
        out = []
        for i, e in enumerate(self.events):
            if e[0] == kind and i > 0 and self.events[i - 1][0] == "sleep":
                out.append(self.events[i - 1][1])
        return out

    def count(self, kind):
        return sum(1 for e in self.events if e[0] == kind)


def ok_detail(job_id, call_no):
    return DetailResult("ok", f"## Responsibilities\n- Own roadmap {job_id}\n\nBody for {job_id}", 200)


def refused_detail(job_id, call_no):
    return DetailResult("refused", None, 429, REFUSAL)


def pair(search):
    """`(term, country)` of a `(term, country, offset)` search tuple."""
    return search[:2]
