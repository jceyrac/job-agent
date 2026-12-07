#!/usr/bin/env python3
"""Read-only schema-drift audit (spec 049, FR-005 / cto C3 / evals V3).

Compares the live DB's schema against the declared schema — a fresh
``JobStorage``, which runs ``core.storage.SCHEMA`` plus its migrations — and
exits non-zero on any drift. Read-only: never writes.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys

from core.schema_drift import derive_declared, diff_live_schema, has_jobs
from core.storage import JobStorage


def declared_schema() -> dict:
    """The declared schema, derived (not hand-copied) from a fresh ``_init_db``."""
    fresh = JobStorage(":memory:")
    return derive_declared(fresh._memory_conn)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit live schema vs declared schema.")
    parser.add_argument("--db", required=True, help="path to the SQLite DB to audit")
    args = parser.parse_args(argv)

    conn = sqlite3.connect(args.db)
    try:
        if not has_jobs(conn):
            print("ERROR: DB has no jobs rows — refusing to audit an empty/missing DB (M1)", file=sys.stderr)
            return 2
        declared = declared_schema()
        drift = diff_live_schema(conn, declared)
    finally:
        conn.close()

    if not drift:
        print("ok — no schema drift")
        return 0

    for d in drift:
        col = f".{d['column']}" if d.get("column") else ""
        idx = f" idx={d['index']}" if d.get("index") else ""
        print(f"{d['table']}{col}{idx}: {d['kind']}")
    print(f"{len(drift)} drift(s) found")
    return 1


if __name__ == "__main__":
    sys.exit(main())
