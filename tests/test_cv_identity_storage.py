"""CV identity storage and validation (spec 054, T009): user-space record, versioned by import."""
import json
import logging
import os

import pytest

from core import cv_identity as ci
from core.storage import JobStorage

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "cv_identity")
SENTINEL = "SENTINEL-054-IDENTITY"


@pytest.fixture
def content():
    with open(os.path.join(FIX, "identity.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def photo():
    with open(os.path.join(FIX, "photo.png"), "rb") as f:
        return f.read()


@pytest.fixture
def db(tmp_path):
    return JobStorage(str(tmp_path / "i.db"), user_id="user-a")


def test_nothing_before_import(db):
    assert db.get_cv_identity() is None
    assert db.get_cv_identity_photo() is None


def test_import_creates_version_one_then_bumps(db, content, photo):
    row = db.import_cv_identity(content, photo)
    assert row["version"] == 1 and row["author"] == "migration"
    assert row["content"] == content and "photo" not in row
    assert row["photo_sha256"] and row["content_sha256"] == ci.content_sha256(content)
    assert db.get_cv_identity_photo() == photo
    row2 = db.import_cv_identity(content, photo)
    assert row2["version"] == 2
    assert db.get_cv_identity()["version"] == 2


def test_photo_is_optional(db, content):
    row = db.import_cv_identity(content, None)
    assert row["photo_sha256"] is None and db.get_cv_identity_photo() is None


def test_user_isolation(tmp_path, content, photo):
    a = JobStorage(str(tmp_path / "i.db"), user_id="user-a")
    b = JobStorage(str(tmp_path / "i.db"), user_id="user-b")
    a.import_cv_identity(content, photo)
    assert b.get_cv_identity() is None and b.get_cv_identity_photo() is None


@pytest.mark.parametrize("mutate,path", [
    (lambda c: c.pop("full_name"), "full_name"),
    (lambda c: c.__setitem__("email", "not-an-email"), "email"),
    (lambda c: c["links"].pop("github"), "links.github"),
    (lambda c: c["contacts"].pop("french"), "contacts.french"),
    (lambda c: c["contacts"]["swiss"].__setitem__("phone", "12"), "contacts.swiss.phone"),
    (lambda c: c["contacts"]["swiss"].pop("location"), "contacts.swiss.location"),
])
def test_validation_rules_name_the_path_and_never_echo(content, mutate, path):
    c = json.loads(json.dumps(content))
    mutate(c)
    errors = ci.validate(c)
    assert any(e["path"] == path for e in errors)
    assert SENTINEL not in json.dumps(errors)


def test_validation_does_not_echo_submitted_values(content):
    c = json.loads(json.dumps(content))
    c["email"] = SENTINEL
    errors = ci.validate(c)
    assert errors and SENTINEL not in json.dumps(errors)


def test_photo_must_be_a_png_within_the_cap(content, photo):
    assert ci.validate_photo(photo) == []
    assert ci.validate_photo(None) == []
    assert ci.validate_photo(b"GIF89a....")
    assert ci.validate_photo(photo + b"\0" * (ci.MAX_PHOTO_BYTES + 1))


def test_invalid_import_raises_and_writes_nothing(db, content, photo):
    bad = json.loads(json.dumps(content))
    bad["email"] = "nope"
    with pytest.raises(ci.IdentityInvalid) as e:
        db.import_cv_identity(bad, photo)
    assert e.value.errors and db.get_cv_identity() is None
    with pytest.raises(ci.IdentityInvalid):
        db.import_cv_identity(content, b"not a png")
    assert db.get_cv_identity() is None


def test_values_never_in_log_records(db, content, photo, caplog):
    c = json.loads(json.dumps(content))
    c["full_name"] = SENTINEL
    with caplog.at_level(logging.DEBUG):
        db.import_cv_identity(c, photo)
        db.get_cv_identity()
    assert SENTINEL not in caplog.text


def test_table_in_schema_and_added_to_old_databases(tmp_path):
    import sqlite3
    p = str(tmp_path / "old.db")
    JobStorage(p)                                   # creates everything
    conn = sqlite3.connect(p)
    conn.execute("DROP TABLE cv_identity")
    conn.commit()
    conn.close()
    JobStorage(p)                                   # reopening recreates it (idempotent, expand only)
    conn = sqlite3.connect(p)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(cv_identity)")}
    conn.close()
    assert {"user_id", "version", "content", "photo", "photo_sha256", "content_sha256", "author",
            "created_at", "updated_at"} <= cols
