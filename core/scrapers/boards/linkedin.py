"""LinkedIn board scraper (spec 051: polite scraping; spec 057: pause and continue).

A static, curated, LinkedIn-only list of searches (Constitution I: never derived
from the ingestion scope or a profile), slow randomised pacing, one page of 10
results per call, listing-only searches followed by description fetches for
postings we do not already have (at most 60 per run, 55-minute wall-clock guard).
A refused request is repeated after a long pause (3 repeats per request); the run
stops on a request refused 4 times, on the 8th refusal of the run, or on a timeout,
and costs only that run (no cooldown). Pure function of its injected inputs
(Constitution VIII): the known-URL list arrives through the plan, the outcome is
reported on `run_report` for the orchestrator to persist. No environment read.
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


# Switzerland is the PO's priority market: a second page (offset 10) is asked for
# straight after the first one (spec 057 FR-004). Other countries get one page.
_SECOND_PAGE_COUNTRIES = ("Switzerland",)
RESULTS_PER_CALL = 10        # one jobspy page


def _build_searches() -> tuple:
    """Static `(term, country, offset)` calls, de-duplicated, page 2 right after page 1."""
    triples = []
    for term in LINKEDIN_TERMS:
        for country in LINKEDIN_COUNTRIES:
            triples.append((term, country, 0))
            if country in _SECOND_PAGE_COUNTRIES:
                triples.append((term, country, RESULTS_PER_CALL))
    triples.extend((term, country, 0) for term, country in _EXTRA_SEARCHES)
    unique, seen = [], set()
    for term, country, offset in triples:
        key = (term.lower(), country.lower(), offset)
        if key not in seen:
            seen.add(key)
            unique.append((term, country, offset))
    return tuple(unique)


LINKEDIN_SEARCHES = _build_searches()

SEARCH_PAUSE = (35, 55)      # seconds between two searches
DETAIL_PAUSE = (15, 30)      # seconds between two description fetches
RETRY_PAUSE = (60, 120)      # seconds before each repeat of a refused request
MAX_RETRIES_PER_REQUEST = 3  # repeats after the first refusal of one request
MAX_REFUSALS_PER_RUN = 8     # refused responses (repeats included) that stop the run
MAX_DESCRIPTIONS_PER_RUN = 60
LINKEDIN_BUDGET_SECONDS = 3300   # no new description fetch after 55 minutes
LISTING_TIMEOUT_SECONDS = 90
PROBE_SEARCHES = 3           # staging probe limits (constructor argument only)
PROBE_DESCRIPTIONS = 5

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
                 detail_fetcher=None, clock=None, probe: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self._known_ids = {i for i in (_job_id(u) for u in (known_urls or [])) if i}
        self._sleep = sleep or time.sleep
        self._rng = rng or random.Random()
        self._detail_fetcher = detail_fetcher
        self._clock = clock or time.monotonic
        self._probe = bool(probe)       # set only by scripts/linkedin_probe.py (staging)
        self._pause_total = 0.0
        self._pause_pending = 0.0       # pause taken since the previous request (for the request log)
        self.request_log: list[dict] = []   # per request: kind, http status, retry number, pause before
        self.run_report: dict = {}
        self._described: dict[str, JobPosting] = {}

    # ── pacing / refusal handling ────────────────────────────────────────────

    def _pause(self, bounds: tuple) -> None:
        delay = self._rng.uniform(*bounds)
        self._pause_total += delay
        self._pause_pending += delay
        self._sleep(delay)

    @staticmethod
    def _listing_refusal(df) -> str | None:
        err = (getattr(df, "attrs", {}) or {}).get("errors", {}).get("linkedin")
        if err and any(m in str(err).lower() for m in _REFUSAL_MARKERS):
            return str(err)
        return None

    @staticmethod
    def _http_of(verdict: str, value) -> int | None:
        """HTTP status of an attempt for the request log (None when unknown)."""
        status = getattr(value, "http_status", None)
        if status is not None:
            return status
        if verdict == "refused":
            err = str((getattr(value, "attrs", {}) or {}).get("errors", {}).get("linkedin", "")).lower()
            return 403 if "403" in err else 429
        return 200 if verdict == "ok" else None

    def _with_retry(self, attempt, label: str, kind: str = "listing"):
        """Run `attempt()` -> (verdict, value), repeating a refused request after a pause.

        verdict: "ok" | "failed" | "refused" | "timeout". A request is repeated up to
        MAX_RETRIES_PER_REQUEST times; the run-wide refusal counter (repeats included)
        stops it at MAX_REFUSALS_PER_RUN. A timeout stops at once (no repeat: the
        abandoned worker thread may still be requesting). Returns the final
        (verdict, value); the caller stops the run on "refused"/"timeout".
        """
        report = self.run_report
        repeats = 0
        while True:
            report["requests"] += 1
            verdict, value = attempt()
            self.request_log.append({"kind": kind, "http": self._http_of(verdict, value), "verdict": verdict,
                                     "retry": repeats, "pause_before": round(self._pause_pending, 1)})
            self._pause_pending = 0.0
            if verdict != "refused":
                return verdict, value
            report["refusals"] += 1
            if report["refusals"] >= MAX_REFUSALS_PER_RUN:
                print(f"  ⛔ [LinkedIn] refusal on {label}: {MAX_REFUSALS_PER_RUN} refusals this run — stopping")
                return verdict, value
            if repeats >= MAX_RETRIES_PER_REQUEST:
                print(f"  ⛔ [LinkedIn] refusal on {label}: {MAX_RETRIES_PER_REQUEST} repeats used — stopping")
                return verdict, value
            repeats += 1
            report["retries"] += 1
            print(f"  ⚠️ [LinkedIn] refusal on {label} — repeat {repeats}/{MAX_RETRIES_PER_REQUEST} "
                  f"after a pause (refusal {report['refusals']}/{MAX_REFUSALS_PER_RUN})")
            self._pause(RETRY_PAUSE)

    # ── fetch ────────────────────────────────────────────────────────────────

    def fetch(self, job_filter: JobFilter) -> list[JobPosting]:
        try:
            import jobspy  # noqa: F401
        except ImportError:
            print(f"[{self.SOURCE_NAME}] python-jobspy not installed — pip install python-jobspy")
            return []

        start = time.time()
        self._started = self._clock()
        self._pause_total = 0.0
        self._pause_pending = 0.0
        self.request_log = []
        report = self.run_report = {
            "outcome": "completed", "searches": 0, "listings": 0, "descriptions": 0,
            "known_skipped": 0, "failed": 0, "no_id": 0, "cap_hit": False, "stopped_at": None, "detail": None,
            "requests": 0, "refusals": 0, "retries": 0, "pause_seconds": 0.0, "descriptions_capped": 0,
        }
        searches = LINKEDIN_SEARCHES[:PROBE_SEARCHES] if self._probe else LINKEDIN_SEARCHES
        self._n_searches = len(searches)
        postings: list[JobPosting] = []
        seen_urls: set[str] = set()
        self._described = {}
        dupes = 0
        try:
            for index, (term, country, offset) in enumerate(searches, start=1):
                if index > 1:
                    self._pause(SEARCH_PAUSE)
                dupes += self._search(index, term, country, offset, postings, seen_urls)
                report["searches"] = index
            report["listings"] = len(postings)
            result = self._describe_unknown(postings)
        except _Stop:
            report["outcome"] = "stopped_429"
            report["listings"] = len(postings)
            result = self._submittable(postings)
        report["pause_seconds"] = round(self._pause_total, 1)
        report["cap_hit"] = report["descriptions_capped"] > 0
        elapsed = time.time() - start
        print(f"  [LinkedIn] {report['outcome']}: searches {report['searches']}/{self._n_searches} | "
              f"listings {report['listings']} (dupes {dupes}) | descriptions {report['descriptions']} | "
              f"known skipped {report['known_skipped']} | failed {report['failed']} | no_id {report['no_id']} | "
              f"requests {report['requests']} | refusals {report['refusals']} | retries {report['retries']} | "
              f"pause {report['pause_seconds']}s | capped {report['descriptions_capped']} | "
              f"submitted {len(result)} | {elapsed:.1f}s")
        return result

    def _is_known(self, posting: JobPosting) -> bool:
        return _job_id(posting.url) in self._known_ids

    def _search(self, index: int, term: str, country: str, offset: int, postings: list, seen_urls: set) -> int:
        """One listing-only call (one page) with the bounded retry. Returns the dupes count."""
        label = f"search {index}/{self._n_searches} '{term}' [{country}] offset {offset}"
        last_df = {"df": None}

        def attempt():
            try:
                df = scrape_with_timeout(
                    LISTING_TIMEOUT_SECONDS,
                    site_name=["linkedin"], search_term=term, location=country,
                    results_wanted=RESULTS_PER_CALL, offset=offset, hours_old=240,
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
        budget = PROBE_DESCRIPTIONS if self._probe else MAX_DESCRIPTIONS_PER_RUN
        if len(unknown) > budget:
            report["descriptions_capped"] = len(unknown) - budget
            print(f"  [LinkedIn] {len(unknown)} unknown jobs, budget {budget}: "
                  f"the rest is left for the next run")
            unknown = unknown[:budget]
        fetcher = self._detail_fetcher or JobspyDetailFetcher()
        described = self._described
        for n, posting in enumerate(unknown, start=1):
            if self._clock() - self._started >= LINKEDIN_BUDGET_SECONDS:
                left = len(unknown) - n + 1
                report["descriptions_capped"] += left
                print(f"  [LinkedIn] {LINKEDIN_BUDGET_SECONDS}s wall-clock guard: {left} descriptions left for the next run")
                break
            if n > 1:
                self._pause(DETAIL_PAUSE)
            job_id = _job_id(posting.url)

            def attempt(job_id=job_id):
                res = fetcher(job_id)
                return res.status, res

            verdict, res = self._with_retry(attempt, f"description {n}/{len(unknown)}", kind="description")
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
