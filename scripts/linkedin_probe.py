"""Staging probe for the LinkedIn scraper (spec 057, R9 / CTO C2 / evals E1).

Runs ONE bounded scrape (3 searches, 5 descriptions) with real LinkedIn requests and
prints counts and a per-request table (kind, HTTP status, retry number, pause before
it). It needs the PO's explicit go, it is meant for the STAGING container only
(`docker compose exec ... python -m scripts.linkedin_probe --staging`), and it writes
nothing: no DB write, no config switch, no posting content printed.
"""
import argparse
import sys

from core.models import JobFilter
from core.scrapers.boards.linkedin import LinkedInScraper
from core.storage import JobStorage
from core.paths import DB_PATH


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--staging", action="store_true", help="confirm this is the staging container")
    args = ap.parse_args(argv)
    if not args.staging:
        print("refusing to run: pass --staging (staging container only, PO go required)", file=sys.stderr)
        return 2
    db = JobStorage(str(DB_PATH))
    scraper = LinkedInScraper(known_urls=db.get_known_urls("linkedin"), probe=True)
    scraper.fetch(JobFilter(titles=[]))
    rep = scraper.run_report
    print("PROBE", {k: rep[k] for k in ("outcome", "searches", "listings", "descriptions", "known_skipped",
                                        "failed", "requests", "refusals", "retries", "pause_seconds",
                                        "descriptions_capped", "stopped_at")})
    print("n  kind         http  retry  pause_before_s")
    for n, r in enumerate(scraper.request_log, start=1):
        print(f"{n:<2} {r['kind']:<12} {str(r['http']):<5} {r['retry']:<6} {r['pause_before']}")
    return 0 if rep["outcome"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
