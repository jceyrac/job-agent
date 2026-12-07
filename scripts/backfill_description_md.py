#!/usr/bin/env python3
"""Optional small backfill (spec 050, US6) — re-fetch a chosen handful of jobs
to populate `jobs.description_md` for testing. Never blocks ingestion.

Greenhouse jobs are fetched from the Greenhouse board API (not the public career
page, which is a JS shell): `boards-api.greenhouse.io/v1/boards/{board}/jobs/{id}?content=true`.
The board token is the company's `ats_identifier` (the monitoring path already
uses it).
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sqlite3
import sys
import urllib.request

from core.html_to_markdown import html_to_markdown

GH_API = "https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{id}?content=true"


def _fetch_url(url: str) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "job-agent/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception:
        return None


def _gh_job_id(url: str) -> str | None:
    """The Greenhouse job id from the custom-domain URL (`?gh_jid=<id>` or `/jobs/<id>`)."""
    m = re.search(r"[?&]gh_jid=(\d+)", url)
    if m:
        return m.group(1)
    m = re.search(r"/jobs/(\d+)", url)
    return m.group(1) if m else None


def _fetch_greenhouse(job_id: str, company_id: int | None, conn) -> str | None:
    """Greenhouse `content` from the board API — clean HTML, no page chrome.

    Returns the *unescaped* HTML (the API entity-encodes the `content` field).
    """
    board = None
    if company_id is not None:
        row = conn.execute(
            "SELECT ats_identifier FROM companies WHERE id = ?", (company_id,)
        ).fetchone()
        if row and row[0]:
            board = row[0]
    if not board:
        return None
    body = _fetch_url(GH_API.format(board=board, id=job_id))
    if body is None:
        return None
    try:
        data = json.loads(body)
    except ValueError:
        return None
    raw = data.get("content") or ""
    return html_lib.unescape(raw) if raw else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-fetch a few jobs to populate description_md.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--ids", required=True, help="comma-separated job ids")
    args = parser.parse_args(argv)

    ids = [i.strip() for i in args.ids.split(",") if i.strip()]
    conn = sqlite3.connect(args.db)
    for job_id in ids:
        row = conn.execute(
            "SELECT url, source, company_id FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        if not row or not row[0]:
            print(f"{job_id}: skipped (no url)")
            continue
        url, source, company_id = row

        html = None
        if source == "Greenhouse":
            gh_id = _gh_job_id(url)
            if not gh_id:
                print(f"{job_id}: skipped (no Greenhouse job id in url)")
                continue
            html = _fetch_greenhouse(gh_id, company_id, conn)
        else:
            html = _fetch_url(url)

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
