#!/usr/bin/env python3
"""Read-only report — headings the fallback rules now catch, and what still
falls through to "other".

Scans every job with `description_md`, runs the same heading→section pipeline as
`split_sections` (junk filter → exact vocabulary → keyword stems → regex patterns)
and reports:
  1. headings caught by the keyword/pattern fallback (previously "other");
  2. headings still unmapped — they fall through to "other".
Junk lines (LinkedIn tags, job ref codes, the job title) and sentence-like bold
lines are excluded and counted separately. Read-only; never writes.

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
    _is_junk_heading,
    _is_list_item,
    _is_sentence_like,
    _normalize_heading,
    _section_for_heading,
    _section_for_keyword,
    _section_for_pattern,
    load_vocabulary,
)


def _classify(stripped: str, line: str, vocab: dict, title: str | None) -> tuple[str, str | None]:
    if _is_list_item(line) or _is_sentence_like(stripped) or _is_junk_heading(stripped, title):
        return ("skipped", None)
    section = _section_for_heading(stripped, vocab)
    if section is not None:
        return ("exact", section)
    section = _section_for_keyword(stripped)
    if section is not None:
        return ("keyword", section)
    section = _section_for_pattern(stripped)
    if section is not None:
        return ("pattern", section)
    return ("other", None)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fallback-vs-'other' heading report (read-only).")
    parser.add_argument("--db", required=True)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        rows = conn.execute(
            "SELECT description_md, title FROM jobs WHERE description_md IS NOT NULL"
        ).fetchall()
    finally:
        conn.close()

    vocab = load_vocabulary()
    caught: Counter[tuple[str, str]] = Counter()
    other: Counter[str] = Counter()
    skipped = 0

    for md, title in rows:
        for line in (md or "").split("\n"):
            stripped = line.strip()
            if not (stripped.startswith("#") or _is_bold_title(stripped)):
                continue
            kind, section = _classify(stripped, line, vocab, title)
            h = _normalize_heading(stripped)
            if kind in ("keyword", "pattern"):
                caught[(h, section)] += 1
            elif kind == "other":
                other[h] += 1
            else:
                skipped += 1

    print(f"jobs with description_md: {len(rows)} · junk/sentence-like lines skipped: {skipped}")
    print()
    print(f"=== caught by keyword/pattern fallback ({len(caught)} distinct) ===")
    for (heading, section), n in caught.most_common(args.limit):
        print(f"{n:4}  {heading}  ->  {section}")
    print()
    print(f"=== still fall through to 'other' ({len(other)} distinct) ===")
    for heading, n in other.most_common(args.limit):
        print(f"{n:4}  {heading}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
