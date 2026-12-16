"""core/cv_identity.py — the CV owner's identity (spec 054): pure validation and hashing.

Contact details and the photo are personal data stored in the database (user space,
Constitution X) and served to the CV agent by the API, like the master CV (spec 052).
This module is pure: no storage import, no I/O, no logging. Errors name a path and a
plain message; they NEVER echo a submitted value.
"""
from __future__ import annotations

import hashlib
import json
import re

MAX_PHOTO_BYTES = 1_000_000
_PNG = b"\x89PNG\r\n\x1a\n"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PROFILES = ("swiss", "french")


class IdentityInvalid(Exception):
    """Validation failed. ``errors`` is a list of ``{path, message}``; no value is echoed."""

    def __init__(self, errors: list[dict]):
        super().__init__("invalid CV identity")
        self.errors = errors


def canonical_dumps(content: dict) -> str:
    return json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_sha256(content: dict) -> str:
    return hashlib.sha256(canonical_dumps(content).encode("utf-8")).hexdigest()


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _phone(v) -> bool:
    return isinstance(v, str) and sum(c.isdigit() for c in v) >= 8 and re.fullmatch(r"[\d\s+().-]+", v) is not None


def validate(content) -> list[dict]:
    """Return ``[{path, message}]`` (empty when valid). Never includes submitted text."""
    errs: list[dict] = []

    def need(path, ok, msg):
        if not ok:
            errs.append({"path": path, "message": msg})

    if not isinstance(content, dict):
        return [{"path": "", "message": "the identity must be an object"}]
    need("full_name", _text(content.get("full_name")), "required")
    need("email", isinstance(content.get("email"), str) and bool(_EMAIL.match(content["email"])), "must be an email address")
    links = content.get("links")
    for k in ("linkedin", "site", "github"):
        need(f"links.{k}", isinstance(links, dict) and _text(links.get(k)), "required")
    contacts = content.get("contacts")
    for prof in PROFILES:
        block = contacts.get(prof) if isinstance(contacts, dict) else None
        if not isinstance(block, dict):
            errs.append({"path": f"contacts.{prof}", "message": "required"})
            continue
        need(f"contacts.{prof}.location", _text(block.get("location")), "required")
        need(f"contacts.{prof}.phone", _phone(block.get("phone")), "must be a phone number")
        need(f"contacts.{prof}.note", isinstance(block.get("note", ""), str), "must be text")
    return errs


def validate_photo(photo: bytes | None) -> list[dict]:
    if photo is None:
        return []
    errs = []
    if not isinstance(photo, (bytes, bytearray)) or not bytes(photo).startswith(_PNG):
        errs.append({"path": "photo", "message": "must be a PNG image"})
    elif len(photo) > MAX_PHOTO_BYTES:
        errs.append({"path": "photo", "message": f"must be at most {MAX_PHOTO_BYTES} bytes"})
    return errs


def photo_sha256(photo: bytes | None) -> str | None:
    return hashlib.sha256(photo).hexdigest() if photo else None
