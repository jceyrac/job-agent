#!/usr/bin/env python3
"""Run the image's storage init against an existing DB, then exit (deploy step "migrate").

Opening ``JobStorage`` applies ``core.storage.SCHEMA`` plus its idempotent, additive
migrations (new tables, nullable columns). deploy.sh runs this with the writers stopped
and after the pre-deploy backup, before the drift audit. It refuses to create a DB:
a missing path is an error, never a fresh empty database.
"""
from __future__ import annotations

import argparse
import os
import sys

from core.storage import JobStorage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply the declared schema and additive migrations.")
    parser.add_argument("--db", required=True, help="path to the existing SQLite DB")
    args = parser.parse_args(argv)
    if not os.path.isfile(args.db):
        print(f"ERROR: {args.db} does not exist — refusing to create a database", file=sys.stderr)
        return 2
    JobStorage(args.db)
    print("storage init ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
