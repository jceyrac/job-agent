"""Indeed scraper using python-jobspy."""

import time

from core.scrapers.base import BaseScraper
from core.scrapers.boards._jobspy_helpers import scrape_with_timeout, add_unique
from core.models import JobFilter, JobPosting

SEARCH_TERMS_INDEED = [
    "product manager",
    "product owner",
    "head of product",
    "product lead",
    "product director",
    "senior product",
    "lead product manager",
]

INDEED_COUNTRIES = [
    "switzerland",
    "france",
    "uk",
    "netherlands",
    "spain",
    "portugal",
    "austria",
    "belgium",
    "ireland",
    "italy",
    "czechia",
    "germany",
    "hungary",
    "türkiye",
]

MAX_CONSECUTIVE_TIMEOUTS = 3

# Countries the ingestion scope may carry (for other sources like HeadHunter)
# that JobSpy's Indeed has no `country_indeed` for — skipped here, not sent.
INDEED_UNSUPPORTED_COUNTRIES = {"russia"}


def _to_indeed_slug(name: str) -> str:
    """Map a display-name location to Indeed's lowercase country slug.
    "United Kingdom" → "uk"; everything else is just lowercased."""
    special = {"united kingdom": "uk"}
    key = name.strip().lower()
    return special.get(key, key)


class IndeedScraper(BaseScraper):
    SOURCE_NAME = "Indeed"
    ENABLED = True

    def fetch(self, job_filter: JobFilter) -> list[JobPosting]:
        all_jobs: list[JobPosting] = []
        seen_urls: set[str] = set()
        total, dupes = 0, 0
        consecutive_timeouts = 0

        terms = job_filter.titles or SEARCH_TERMS_INDEED
        raw_locs = self._locations
        countries = [_to_indeed_slug(n) for n in raw_locs] if raw_locs else INDEED_COUNTRIES

        for term in terms:
            for country in countries:
                if country in INDEED_UNSUPPORTED_COUNTRIES:
                    print(f"  ⚠️ [Indeed] '{term}' [{country}]: unsupported country — skipped")
                    continue
                results_wanted = 50 if country == "switzerland" else 25
                try:
                    df = scrape_with_timeout(
                        60,
                        site_name=["indeed"],
                        search_term=term,
                        results_wanted=results_wanted,
                        hours_old=240,
                        country_indeed=country,
                        verbose=0,
                    )
                    if df is None:
                        consecutive_timeouts += 1
                        print(
                            f"  ⚠️ [Indeed] '{term}' [{country}]: timed out "
                            f"({consecutive_timeouts}/{MAX_CONSECUTIVE_TIMEOUTS})"
                        )
                        if consecutive_timeouts >= MAX_CONSECUTIVE_TIMEOUTS:
                            self.report_disable(
                                f"{MAX_CONSECUTIVE_TIMEOUTS} consecutive timeouts — likely IP block"
                            )
                            return all_jobs
                        time.sleep(2)
                        continue
                    consecutive_timeouts = 0
                    new, skipped = add_unique(df, "Indeed", seen_urls, all_jobs)
                    total += new
                    dupes += skipped
                    print(f"  [Indeed]   '{term}' [{country}]: {new} new, {skipped} dupes")
                except Exception as e:
                    print(f"  ⚠️ Indeed '{term}' [{country}]: {e}")
                time.sleep(2)

        print(f"  [Indeed] Total: {total} | Dupes: {dupes} | Unique: {len(all_jobs)}")
        return all_jobs
