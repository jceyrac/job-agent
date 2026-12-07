#!/usr/bin/env python3
"""One-shot schema-drift rebuild migration (spec 049, FR-001/003/008).

Rebuilds drifted tables (``status_history`` id + same-status collapse; the
``user_id`` NOT NULL tables), backfills ``user_id``, verifies counts, records
the migration. Takes a backup first, is idempotent, and must never run during
the month-end freeze.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time

from core.schema_drift import (
    SchemaDriftError,
    derive_declared,
    diff_live_schema,
    has_jobs,
    rebuild_drifted_tables,
)
from core.storage import JobStorage

MIGRATION_NAME = "schema_drift_rebuild_20261206"


def declared_schema() -> dict:
    """The declared schema, derived from a fresh ``_init_db``."""
    fresh = JobStorage(":memory:")
    return derive_declared(fresh._memory_conn)


def _backup(src: str, backup_dir: str) -> str:
    os.makedirs(backup_dir, exist_ok=True)
    dst = os.path.join(backup_dir, f"jobs_pre_drift_{int(time.time())}.db")
    src_conn = sqlite3.connect(src)
    try:
        dst_conn = sqlite3.connect(dst)
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()
    return dst


def _default_user_id(conn) -> str | None:
    row = conn.execute("SELECT value FROM config WHERE key = 'default_user_id'").fetchone()
    return row[0] if row else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebuild drifted tables to the declared schema.")
    parser.add_argument("--db", required=True)
    parser.add_argument("--backup-dir", default="/tmp")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the drift + expected rebuild, write nothing")
    parser.add_argument("--no-collapse", action="store_true",
                        help="keep every status_history row (skip the same-status collapse)")
    args = parser.parse_args(argv)

    declared = declared_schema()
    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        if not has_jobs(conn):
            print("ERROR: DB has no jobs rows — refusing to migrate an empty/missing DB (M1)", file=sys.stderr)
            return 2
        drift = diff_live_schema(conn, declared)
        if not drift:
            print("no drift — nothing to do")
            return 0

        if args.dry_run:
            print("DRY RUN — drift that a rebuild would fix:")
            for d in drift:
                col = f".{d['column']}" if d.get("column") else ""
                print(f"  {d['table']}{col}: {d['kind']}")
            sh = conn.execute("SELECT COUNT(*) FROM status_history").fetchone()[0]
            nj = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            print(f"read: status_history={sh} jobs={nj}")
            return 0

        backup = _backup(args.db, args.backup_dir)
        print(f"backup: {backup}")

        default_user_id = _default_user_id(conn)
        if not default_user_id:
            raise SchemaDriftError("no default_user_id — cannot backfill user_id")

        applied = conn.execute(
            "SELECT 1 FROM migrations WHERE name = ?", (MIGRATION_NAME,)
        ).fetchone()
        if applied:
            print(f"migration {MIGRATION_NAME} already applied — no-op")
            return 0

        conn.execute("BEGIN IMMEDIATE")
        try:
            report = rebuild_drifted_tables(
                conn, declared, default_user_id=default_user_id,
                collapse=not args.no_collapse,
            )
            conn.execute(
                "INSERT INTO migrations (name, applied_at) VALUES (?, ?)",
                (MIGRATION_NAME, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

        for table, r in sorted(report.items()):
            flag = "OK" if r["verified"] else "MISMATCH"
            print(f"{table}: before={r['before']} after={r['after']} verified={flag}")
        print(f"migration complete: {MIGRATION_NAME}")
        return 0
    finally:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
