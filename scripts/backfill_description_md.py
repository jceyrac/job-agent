#!/usr/bin/env python3
"""Optional small backfill (spec 050, US6) — re-fetch a chosen handful of jobs
to populate `jobs.description_md` for testing. Never blocks ingestion.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
import urllib.request

from core.html_to_markdown import html_to_markdown


def _fetch(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "job-agent/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-fetch a few jobs to populate description_md.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--ids", required=True, help="comma-separated job ids")
    args = parser.parse_args(argv)

    ids = [i.strip() for i in args.ids.split(",") if i.strip()]
    conn = sqlite3.connect(args.db)
    for job_id in ids:
        row = conn.execute(
            "SELECT url FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if not row or not row[0]:
            print(f"{job_id}: skipped (no url)")
            continue
        html = _fetch(row[0])
        if html is None:
            print(f"{job_id}: fetch failed")
            continue
        md = html_to_markdown(html)
        conn.execute(
            "UPDATE jobs SET description_md = ? WHERE id = ?", (md, job_id)
        )
        conn.commit()
        print(f"{job_id}: description_md written ({len(md)} chars)")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
