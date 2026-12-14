"""Master CV — one-time import and read-only checks (spec 052).

Usage (run in the api container; the master file is piped over ssh, never copied
to the server — see docs/master-cv.md):

  python -m scripts.master_cv import -          # stdin = the legacy cv_data_master.json
  python -m scripts.master_cv show
  python -m scripts.master_cv export --sha256

Everything printed is a count, a version, a size, a hash or PASS/FAIL. Master
text is personal data and is never printed, logged or put in an error message.

``import`` refuses when the user already has a version (no second v1) and when no
database backup younger than one hour exists in the backup directory (the
``scripts/backup_db.py`` mechanism ``scripts/deploy.sh`` already uses). It stores
nothing unless the export of the imported master is byte-identical (SHA-256 of
the canonical dump) to the input.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

from core import master_cv
from core.paths import DB_PATH, data_path
from core.storage import JobStorage

BACKUP_MAX_AGE_SECONDS = 3600
EXIT_FAIL = 1       # bad input or parity failure
EXIT_REFUSED = 2    # refused: a version exists, or no fresh backup


def _counts(content: dict) -> str:
    n_opt = sum(1 for r in (content.get("roles") or []) + (content.get("optional_roles") or [])
                for b in r.get("bullets") or [] if b.get("use") == "if_relevant")
    keys = len((content.get("layout") or {}).get("optional_order") or [])
    parts = [f"{k}={len(content.get(k) or [])}" for k in
             ("roles", "optional_roles", "competencies", "education", "optional_education",
              "languages", "interests")]
    return " ".join(parts + [f"optional_bullets_keys={keys}", f"optional_bullets={n_opt}"])


def _fresh_backup_age(backup_dir: str) -> float | None:
    """Age in seconds of the newest ``jobs_*.db`` backup, or None when there is none."""
    files = glob.glob(os.path.join(backup_dir, "jobs_*.db"))
    if not files:
        return None
    return time.time() - max(os.path.getmtime(f) for f in files)


def _import(args, stdin) -> int:
    store = JobStorage(args.db, user_id=args.user)
    if store.get_master_cv() is not None:
        print("REFUSED: this user already has a master CV version (no second v1).")
        return EXIT_REFUSED
    age = _fresh_backup_age(args.backup_dir)
    if age is None or age > BACKUP_MAX_AGE_SECONDS:
        print("REFUSED: no database backup younger than 1 hour in the backup directory; "
              "take one first (see docs/master-cv.md).")
        return EXIT_REFUSED
    print(f"backup ok (newest is {int(age // 60)} min old)")

    raw = stdin.read()
    try:
        legacy = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        print("FAIL: the input is not valid JSON.")
        return EXIT_FAIL
    try:
        content = master_cv.from_legacy(legacy)
    except master_cv.MasterCVError as exc:
        print(f"FAIL: {exc}")
        return EXIT_FAIL

    # S3 — what a save would refuse in the master as it is today (report only).
    report = master_cv.rule_counts(master_cv.validate(content))
    print("import report (save rules the legacy master would fail): "
          + " ".join(f"{r}={report.get(r, 0)}" for r in master_cv.IMPORT_RULES))
    print("sections: " + _counts(content))

    in_hash = master_cv.sha256_text(master_cv.canonical_dumps(legacy))
    out_hash = master_cv.sha256_text(master_cv.canonical_dumps(master_cv.to_legacy(content)))
    print(f"input sha256={in_hash}")
    print(f"export sha256={out_hash}")
    if in_hash != out_hash:
        print("FAIL: the export differs from the input; nothing was stored.")
        return EXIT_FAIL
    try:
        row = store.import_master_cv(content)
    except master_cv.MasterCVExists:
        print("REFUSED: this user already has a master CV version (no second v1).")
        return EXIT_REFUSED
    print(f"PASS: stored version {row['version']} ({row['size_bytes']} bytes, author {row['author']}), "
          f"export sha256 equals the input")
    return 0


def _show(args) -> int:
    row = JobStorage(args.db, user_id=args.user).get_master_cv()
    if row is None:
        print("no master CV imported yet")
        return EXIT_FAIL
    print(f"version={row['version']} author={row['author']} created_at={row['created_at']} "
          f"size_bytes={row['size_bytes']}")
    print(_counts(row["content"]))
    print(f"content_sha256={row['content_sha256']}")
    print(f"export_sha256={row['export_sha256']}")
    return 0


def _export(args) -> int:
    row = JobStorage(args.db, user_id=args.user).get_master_cv()
    if row is None:
        print("no master CV imported yet")
        return EXIT_FAIL
    print(row["export_sha256"])
    return 0


def main(argv: list[str] | None = None, stdin=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.master_cv", description=__doc__.split("\n")[0])
    parser.add_argument("--db", default=DB_PATH, help="SQLite DB (default: the active data dir)")
    parser.add_argument("--user", default=None, help="user id (default: the default user)")
    parser.add_argument("--backup-dir", default=data_path("backups"))
    sub = parser.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import", help="import the legacy master from stdin ('-') as version 1")
    imp.add_argument("source", choices=["-"])
    sub.add_parser("show", help="version, counts and hashes of the current master")
    exp = sub.add_parser("export", help="hash of the legacy-shape export")
    exp.add_argument("--sha256", action="store_true", required=True)
    # the shared options may also follow the sub-command (as the runbook writes them)
    for p in (imp, exp, sub.choices["show"]):
        p.add_argument("--db", default=argparse.SUPPRESS)
        p.add_argument("--user", default=argparse.SUPPRESS)
        p.add_argument("--backup-dir", default=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.cmd == "import":
        return _import(args, stdin if stdin is not None else sys.stdin.buffer)
    if args.cmd == "show":
        return _show(args)
    return _export(args)


if __name__ == "__main__":
    sys.exit(main())
