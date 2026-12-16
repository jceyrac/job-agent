"""CV identity: pack on the owner's machine, import in the api container (spec 054).

Contact details and the photo are personal data stored in the database (user
space). The repository is public, so they never live in git or in a file on the
server. Run by the owner only:

  python -m scripts.cv_identity pack --identity <identity.json> [--photo <photo.png>] --out <pack.json>
  <pack.json piped over ssh> | docker compose exec -T api python -m scripts.cv_identity import -
  python -m scripts.cv_identity show

Everything printed is a count, a version, a size, a hash or PASS/FAIL. Values are
never printed, logged or put in an error message. ``import`` refuses without a
database backup younger than one hour (same rule as ``scripts/master_cv.py``) and
validates before it stores; a second import replaces the identity as version + 1.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import glob
import json
import os
import sys
import time

from core import cv_identity
from core.paths import DB_PATH, data_path
from core.storage import JobStorage

BACKUP_MAX_AGE_SECONDS = 3600
EXIT_FAIL = 1       # bad input
EXIT_REFUSED = 2    # refused: no fresh backup


def _fresh_backup_age(backup_dir: str) -> float | None:
    files = glob.glob(os.path.join(backup_dir, "jobs_*.db"))
    if not files:
        return None
    return time.time() - max(os.path.getmtime(f) for f in files)


def _report(errors: list[dict]) -> None:
    for e in errors:
        print(f"  - {e['path'] or '(root)'}: {e['message']}")


def _pack(args) -> int:
    try:
        with open(args.identity, encoding="utf-8") as f:
            content = json.load(f)
    except (OSError, ValueError):
        print("FAIL: the identity file is missing or is not valid JSON.")
        return EXIT_FAIL
    photo = None
    if args.photo:
        try:
            with open(args.photo, "rb") as f:
                photo = f.read()
        except OSError:
            print("FAIL: the photo file cannot be read.")
            return EXIT_FAIL
    errors = cv_identity.validate(content) + cv_identity.validate_photo(photo)
    if errors:
        print("FAIL: the identity is invalid; nothing was written.")
        _report(errors)
        return EXIT_FAIL
    pack = {"identity": content, "photo_b64": base64.b64encode(photo).decode("ascii") if photo else None}
    fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False)
    os.chmod(args.out, 0o600)
    print(f"PASS: packed identity (content sha256={cv_identity.content_sha256(content)}, "
          f"photo={'%d bytes, sha256=%s' % (len(photo), cv_identity.photo_sha256(photo)) if photo else 'none'}) "
          f"to the owner-only file {os.path.basename(args.out)}")
    return 0


def _import(args, stdin) -> int:
    age = _fresh_backup_age(args.backup_dir)
    if age is None or age > BACKUP_MAX_AGE_SECONDS:
        print("REFUSED: no database backup younger than 1 hour in the backup directory; "
              "take one first (see docs/cv-identity.md).")
        return EXIT_REFUSED
    print(f"backup ok (newest is {int(age // 60)} min old)")
    try:
        pack = json.loads(stdin.read().decode("utf-8"))
        content = pack["identity"]
        b64 = pack.get("photo_b64")
        photo = base64.b64decode(b64, validate=True) if b64 else None
    except (ValueError, KeyError, TypeError, UnicodeDecodeError, binascii.Error):
        print("FAIL: the input is not a valid identity pack.")
        return EXIT_FAIL
    try:
        row = JobStorage(args.db, user_id=args.user).import_cv_identity(content, photo)
    except cv_identity.IdentityInvalid as exc:
        print("FAIL: the identity is invalid; nothing was stored.")
        _report(exc.errors)
        return EXIT_FAIL
    print(f"PASS: stored version {row['version']} (content sha256={row['content_sha256']}, "
          f"photo sha256={row['photo_sha256'] or 'none'}, author {row['author']})")
    return 0


def _show(args) -> int:
    store = JobStorage(args.db, user_id=args.user)
    row = store.get_cv_identity()
    if row is None:
        print("no CV identity imported yet")
        return EXIT_FAIL
    photo = store.get_cv_identity_photo()
    print(f"version={row['version']} author={row['author']} updated_at={row['updated_at']} "
          f"photo_bytes={len(photo) if photo else 0}")
    print(f"content_sha256={row['content_sha256']}")
    print(f"photo_sha256={row['photo_sha256'] or 'none'}")
    return 0


def main(argv: list[str] | None = None, stdin=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.cv_identity", description=__doc__.split("\n")[0])
    parser.add_argument("--db", default=DB_PATH)
    parser.add_argument("--user", default=None)
    parser.add_argument("--backup-dir", default=data_path("backups"))
    sub = parser.add_subparsers(dest="cmd", required=True)
    pk = sub.add_parser("pack", help="validate the identity file and photo, write an owner-only pack")
    pk.add_argument("--identity", required=True)
    pk.add_argument("--photo")
    pk.add_argument("--out", required=True)
    imp = sub.add_parser("import", help="import a pack from stdin ('-')")
    imp.add_argument("source", choices=["-"])
    sh = sub.add_parser("show", help="version, sizes and hashes only")
    for p in (imp, sh):
        p.add_argument("--db", default=argparse.SUPPRESS)
        p.add_argument("--user", default=argparse.SUPPRESS)
        p.add_argument("--backup-dir", default=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.cmd == "pack":
        return _pack(args)
    if args.cmd == "import":
        return _import(args, stdin if stdin is not None else sys.stdin.buffer)
    return _show(args)


if __name__ == "__main__":
    sys.exit(main())
