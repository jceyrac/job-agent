#!/usr/bin/env python3
"""Read-only report — section headings the keyword fallback now catches, and the
ones that still fall through to "other".

Scans every job with `description_md`, runs the same heading→section detection
as `split_sections` (exact vocabulary, then the substring keyword fallback), and
reports:
  1. headings the keyword fallback now maps to a section (previously "other");
  2. headings still unmapped — they fall through to "other".
Read-only; never writes.

Usage:
  python -m scripts.heading_other_report --db data/jobs.db [--limit 50]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from collections import Counter

from core.description_sections import (
    _is_bold_title,
    _normalize_heading,
    _section_for_heading,
    _section_for_keyword,
    load_vocabulary,
)


def _classify_heading(stripped: str, vocab: dict) -> tuple[str, str | None]:
    """("exact", section) | ("keyword", section) | ("other", None)."""
    section = _section_for_heading(stripped, vocab)
    if section is not None:
        return ("exact", section)
    section = _section_for_keyword(stripped)
    if section is not None:
        return ("keyword", section)
    return ("other", None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Keyword-fallback vs 'other' heading report (read-only).")
    parser.add_argument("--db", required=True)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        rows = conn.execute(
            "SELECT description_md FROM jobs WHERE description_md IS NOT NULL"
        ).fetchall()
    finally:
        conn.close()

    vocab = load_vocabulary()
    keyword_counts: Counter[tuple[str, str]] = Counter()
    other_counts: Counter[str] = Counter()

    for (md,) in rows:
        for line in (md or "").split("\n"):
            stripped = line.strip()
            if not (stripped.startswith("#") or _is_bold_title(stripped)):
                continue
            kind, section = _classify_heading(stripped, vocab)
            h = _normalize_heading(stripped)
            if kind == "keyword":
                keyword_counts[(h, section)] += 1
            elif kind == "other":
                other_counts[h] += 1

    print(f"jobs with description_md: {len(rows)}")
    print()
    print(f"=== caught by keyword fallback ({len(keyword_counts)} distinct) ===")
    for (heading, section), n in keyword_counts.most_common(args.limit):
        print(f"{n:4}  {heading}  ->  {section}")
    print()
    print(f"=== still fall through to 'other' ({len(other_counts)} distinct) ===")
    for heading, n in other_counts.most_common(args.limit):
        print(f"{n:4}  {heading}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
