"""scripts/dev/staging_seed.py — prepare a STAGING copy of the database for the CV runner (spec 054, T036).

Run by ``scripts/staging.sh up`` inside the staging volume only (never prod):

    python -m scripts.dev.staging_seed --fixtures /fixtures

* switches the LinkedIn scraper off in the staging copy (a staging probe must never reach LinkedIn);
* switches the app flags on (``cv_prepare_enabled``);
* imports a SYNTHETIC CV identity (and photo) from the fixtures, replacing whatever the copy held;
* imports the synthetic master CV only when the copy has none (a real master already imported in
  production is kept as it is).

Prints counts and ids only; never contact details, CV text or tokens.
"""
from __future__ import annotations

import argparse
import json
import os

from core import master_cv
from core.paths import DB_PATH
from core.storage import JobStorage


def seed(db_path: str, fixtures: str) -> dict:
    db = JobStorage(db_path)
    db.set_config("scraper.linkedin.enabled", "false")
    db.set_config("cv_prepare_enabled", "on")
    with open(os.path.join(fixtures, "cv_identity", "identity.json"), encoding="utf-8") as f:
        identity = json.load(f)
    with open(os.path.join(fixtures, "cv_identity", "photo.png"), "rb") as f:
        photo = f.read()
    ident = db.import_cv_identity(identity, photo)
    master = db.get_master_cv()
    imported = False
    if master is None:
        with open(os.path.join(fixtures, "master_cv", "legacy_master.json"), encoding="utf-8") as f:
            master = db.import_master_cv(master_cv.from_legacy(json.load(f)))
        imported = True
    return {"linkedin": db.get_config("scraper.linkedin.enabled"),
            "cv_prepare_enabled": db.get_config("cv_prepare_enabled"),
            "identity_version": ident["version"], "master_version": master["version"],
            "master_imported_synthetic": imported}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", required=True)
    ap.add_argument("--db", default=DB_PATH)
    args = ap.parse_args(argv)
    for k, v in seed(args.db, args.fixtures).items():
        print(f"{k}={v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
