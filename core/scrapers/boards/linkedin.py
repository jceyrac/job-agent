"""LinkedIn board scraper (spec 051: polite scraping).

A static, curated, LinkedIn-only list of searches (Constitution I: never derived
from the ingestion scope or a profile), slow randomised pacing, listing-only
searches followed by description fetches for postings we do not already have,
a bounded retry and a stop at the second consecutive refusal. Pure function of
its injected inputs (Constitution VIII): the known-URL list arrives through the
plan, the outcome is reported on `run_report` for the orchestrator to persist.
"""
import dataclasses
import random
import re
import time
import traceback

from core.scrapers.base import BaseScraper
from core.scrapers.boards._jobspy_helpers import (
    add_unique, flatten_description, scrape_with_timeout,
)
from core.scrapers.boards._linkedin_detail import JobspyDetailFetcher
from core.models import JobFilter, JobPosting

LINKEDIN_TERMS = ("product manager", "product owner", "head of product", "product lead")
LINKEDIN_COUNTRIES = ("Switzerland", "France", "United Kingdom", "Netherlands", "Germany", "Austria")
# "chef de produit" is searched in France only (PO decision, A8).
_EXTRA_SEARCHES = (("chef de produit", "France"),)


def _build_searches() -> tuple:
    pairs, seen = [], set()
    for term in LINKEDIN_TERMS:
        for country in LINKEDIN_COUNTRIES:
            pairs.append((term, country))
    pairs.extend(_EXTRA_SEARCHES)
    unique = []
    for term, country in pairs:
        key = (term.lower(), country.lower())
        if key not in seen:
            seen.add(key)
            unique.append((term, country))
    return tuple(unique)


LINKEDIN_SEARCHES = _build_searches()

SEARCH_PAUSE = (8, 20)       # seconds between two searches
DETAIL_PAUSE = (2, 5)        # seconds between two description fetches
RETRY_PAUSE = (20, 40)       # seconds before the single repeat of a refused request
MAX_RETRIES_PER_RUN = 3
MAX_DESCRIPTIONS_PER_RUN = 150
LISTING_TIMEOUT_SECONDS = 90

_JOB_ID_RE = re.compile(r"/jobs/view/(?:[^/?#]*?-)?(\d+)")
_REFUSAL_MARKERS = ("status code 429", "status code 403", "blocked")


def _job_id(url: str | None) -> str | None:
    m = _JOB_ID_RE.search(url or "")
    return m.group(1) if m else None


class _Stop(Exception):
    """Raised inside fetch to unwind to the report when the run must stop."""


class LinkedInScraper(BaseScraper):
    SOURCE_NAME = "LinkedIn"
    ENABLED = True

    def __init__(self, *args, known_urls: list[str] | None = None, sleep=None, rng=None,
                 detail_fetcher=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._known_ids = {i for i in (_job_id(u) for u in (known_urls or [])) if i}
        self._sleep = sleep or time.sleep
        self._rng = rng or random.Random()
        self._detail_fetcher = detail_fetcher
        self._retries_used = 0
        self.run_report: dict = {}
        self._described: dict[str, JobPosting] = {}

    # ── pacing / refusal handling ────────────────────────────────────────────

    def _pause(self, bounds: tuple) -> None:
        self._sleep(self._rng.uniform(*bounds))

    @staticmethod
    def _listing_refusal(df) -> str | None:
        err = (getattr(df, "attrs", {}) or {}).get("errors", {}).get("linkedin")
        if err and any(m in str(err).lower() for m in _REFUSAL_MARKERS):
            return str(err)
        return None

    def _with_retry(self, attempt, label: str):
        """Run `attempt()` -> (verdict, value); one repeat after a refusal, capped per run.

        verdict: "ok" | "failed" | "refused" | "timeout". A timeout stops at once (no
        repeat: the abandoned worker thread may still be requesting). Returns the
        final (verdict, value); the caller stops the run on "refused"/"timeout".
        """
        verdict, value = attempt()
        if verdict != "refused":
            return verdict, value
        if self._retries_used >= MAX_RETRIES_PER_RUN:
            print(f"  ⛔ [LinkedIn] refusal on {label}: retry cap ({MAX_RETRIES_PER_RUN}) reached — stopping")
            return verdict, value
        self._retries_used += 1
        print(f"  ⚠️ [LinkedIn] refusal on {label} — one repeat after a pause "
              f"(retry {self._retries_used}/{MAX_RETRIES_PER_RUN})")
        self._pause(RETRY_PAUSE)
        return attempt()

    # ── fetch ────────────────────────────────────────────────────────────────

    def fetch(self, job_filter: JobFilter) -> list[JobPosting]:
        try:
            import jobspy  # noqa: F401
        except ImportError:
            print(f"[{self.SOURCE_NAME}] python-jobspy not installed — pip install python-jobspy")
            return []

        start = time.time()
        report = self.run_report = {
            "outcome": "completed", "searches": 0, "listings": 0, "descriptions": 0,
            "known_skipped": 0, "failed": 0, "no_id": 0, "cap_hit": False, "stopped_at": None, "detail": None,
        }
        postings: list[JobPosting] = []
        seen_urls: set[str] = set()
        self._described = {}
        dupes = 0
        try:
            for index, (term, country) in enumerate(LINKEDIN_SEARCHES, start=1):
                if index > 1:
                    self._pause(SEARCH_PAUSE)
                dupes += self._search(index, term, country, postings, seen_urls)
                report["searches"] = index
            report["listings"] = len(postings)
            result = self._describe_unknown(postings)
        except _Stop:
            report["outcome"] = "stopped_429"
            report["listings"] = len(postings)
            result = self._submittable(postings)
        elapsed = time.time() - start
        print(f"  [LinkedIn] {report['outcome']}: searches {report['searches']}/{len(LINKEDIN_SEARCHES)} | "
              f"listings {report['listings']} (dupes {dupes}) | descriptions {report['descriptions']} | "
              f"known skipped {report['known_skipped']} | failed {report['failed']} | no_id {report['no_id']} | "
              f"submitted {len(result)} | {elapsed:.1f}s")
        return result

    def _is_known(self, posting: JobPosting) -> bool:
        return _job_id(posting.url) in self._known_ids

    def _search(self, index: int, term: str, country: str, postings: list, seen_urls: set) -> int:
        """One listing-only search with the bounded retry. Returns the dupes count."""
        results_wanted = 25 if country == "Switzerland" else 15
        label = f"search {index}/{len(LINKEDIN_SEARCHES)} '{term}' [{country}]"
        last_df = {"df": None}

        def attempt():
            try:
                df = scrape_with_timeout(
                    LISTING_TIMEOUT_SECONDS,
                    site_name=["linkedin"], search_term=term, location=country,
                    results_wanted=results_wanted, hours_old=240,
                    fetch_description=False, verbose=0,
                )
            except Exception as e:  # unexpected: trace it, move on (FR-010)
                print(f"  ⚠️ [LinkedIn] '{term}' [{country}]: {type(e).__name__}: {e}")
                print(traceback.format_exc())
                return "failed", None
            if df is None:
                print(f"  ⚠️ [LinkedIn] {label}: timed out")
                return "timeout", None
            last_df["df"] = df
            refusal = self._listing_refusal(df)
            if refusal:
                return "refused", df
            return "ok", df

        verdict, df = self._with_retry(attempt, label)
        if verdict == "timeout":
            self._stop(index, f"{label}: timed out")
        if verdict == "refused":
            partial = df if df is not None else last_df["df"]
            if partial is not None and len(partial):
                add_unique(partial, "LinkedIn", seen_urls, postings)
            self._stop(index, self._listing_refusal(partial) if partial is not None else "refused")
        if verdict != "ok" or df is None:
            return 0
        new, skipped = add_unique(df, "LinkedIn", seen_urls, postings)
        print(f"  [LinkedIn] '{term}' [{country}]: {new} new, {skipped} dupes")
        return skipped

    def _stop(self, index: int, detail: str | None, stage: str = "listing") -> None:
        self.run_report["stopped_at"] = index
        self.run_report["detail"] = f"{stage}: {detail}" if detail else stage
        print(f"  ⛔ [LinkedIn] stopped at {stage} step {index}: {detail}")
        raise _Stop()

    def _describe_unknown(self, postings: list[JobPosting]) -> list[JobPosting]:
        """Fetch descriptions for unknown postings only; known ones pass through untouched."""
        report = self.run_report
        known = [p for p in postings if self._is_known(p)]
        unknown = [p for p in postings if not self._is_known(p) and _job_id(p.url)]
        report["known_skipped"] = len(known)
        report["no_id"] = sum(1 for p in postings if not _job_id(p.url))
        if len(unknown) > MAX_DESCRIPTIONS_PER_RUN:
            report["cap_hit"] = True
            print(f"  [LinkedIn] {len(unknown)} unknown jobs, cap {MAX_DESCRIPTIONS_PER_RUN}: "
                  f"the rest is left for the next run")
            unknown = unknown[:MAX_DESCRIPTIONS_PER_RUN]
        fetcher = self._detail_fetcher or JobspyDetailFetcher()
        described = self._described
        for n, posting in enumerate(unknown, start=1):
            if n > 1:
                self._pause(DETAIL_PAUSE)
            job_id = _job_id(posting.url)

            def attempt(job_id=job_id):
                res = fetcher(job_id)
                return res.status, res

            verdict, res = self._with_retry(attempt, f"description {n}/{len(unknown)}")
            if verdict == "refused":
                self._stop(report["searches"], getattr(res, "detail", None), stage=f"description {n}/{len(unknown)}")
            if verdict != "ok":
                report["failed"] += 1
                print(f"  ⚠️ [LinkedIn] description {job_id} failed ({getattr(res, 'detail', None)}) — dropped, retried next run")
                continue
            report["descriptions"] += 1
            described[posting.url] = dataclasses.replace(
                posting, description_md=res.description_md,
                description=flatten_description(res.description_md) or None)
        return self._submittable(postings)

    def _submittable(self, postings: list[JobPosting]) -> list[JobPosting]:
        """Known postings (last_seen refresh only) and unknown ones that got a description.
        An unknown posting without a description is left for the next run (O4): the
        stored description is never updated later, so submitting it would pin it empty."""
        return [self._described.get(p.url, p) for p in postings
                if self._is_known(p) or p.url in self._described]
