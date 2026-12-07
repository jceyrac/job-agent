#!/usr/bin/env python3
"""Read-only coverage report — per source, the share of `new` jobs with ≥ 2 sections.

The baseline for the deferred SC-002 target (spec 050). Read-only; never writes.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import defaultdict

from core.description_sections import split_flat_text, split_sections


def _section_count(md: str | None, desc: str | None) -> int:
    """Sections a job would get: Markdown split when present, else the flat split."""
    if md:
        return len(split_sections(md))
    return len(split_flat_text(desc or ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Per-source section coverage (read-only).")
    parser.add_argument("--db", required=True)
    parser.add_argument("--min-sections", type=int, default=2)
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        rows = conn.execute(
            """SELECT j.source, j.description_md, j.description
               FROM jobs j
               LEFT JOIN job_tracking t ON t.job_id = j.id
               WHERE t.job_id IS NULL OR t.status = 'new'"""
        ).fetchall()
    finally:
        conn.close()

    per_source: dict[str, list[int]] = defaultdict(list)
    covered = 0
    for source, md, desc in rows:
        n = _section_count(md, desc)
        per_source[source or "unknown"].append(n)
        if n >= args.min_sections:
            covered += 1

    total = len(rows)
    if total:
        print(f"new jobs: {total} · with ≥{args.min_sections} sections: "
              f"{covered} ({100 * covered / total:.1f}%)")
    else:
        print("new jobs: 0")
    for source in sorted(per_source, key=lambda s: -sum(per_source[s])):
        counts = per_source[source]
        n = len(counts)
        cov = sum(1 for c in counts if c >= args.min_sections)
        print(f"{source}: {n} jobs, {cov} with ≥{args.min_sections} sections "
              f"({100 * cov / n:.1f}%)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
