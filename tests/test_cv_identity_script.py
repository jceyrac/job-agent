"""CV identity import script (spec 054, T013): pack on the owner's machine, import in the api container."""
import base64
import io
import json
import os
import stat
import time

import pytest

from core import cv_identity as ci
from core.storage import JobStorage
from scripts import cv_identity as script

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "cv_identity")
SENTINEL = "SENTINEL-054-IDENTITY"


@pytest.fixture
def env(tmp_path):
    db = str(tmp_path / "s.db")
    JobStorage(db)
    backups = tmp_path / "backups"
    backups.mkdir()
    return db, backups


def fresh_backup(backups, age_minutes=0):
    p = backups / "jobs_20261216_080000.db"
    p.write_bytes(b"x")
    t = time.time() - age_minutes * 60
    os.utime(p, (t, t))


def run(argv, capsys, stdin=b""):
    code = script.main(argv, stdin=io.BytesIO(stdin))
    out = capsys.readouterr()
    return code, out.out, out.err


def base(env):
    db, backups = env
    return ["--db", db, "--backup-dir", str(backups)]


def make_pack(tmp_path, capsys, name=SENTINEL):
    ident = json.load(open(os.path.join(FIX, "identity.json"), encoding="utf-8"))
    ident["full_name"] = name
    idf = tmp_path / "identity.json"
    idf.write_text(json.dumps(ident), encoding="utf-8")
    out = tmp_path / "pack.json"
    code, so, se = run(["pack", "--identity", str(idf), "--photo", os.path.join(FIX, "photo.png"),
                        "--out", str(out)], capsys)
    return code, so, se, out


def test_pack_writes_an_owner_only_file_and_prints_no_values(tmp_path, capsys):
    code, out, err, pack = make_pack(tmp_path, capsys)
    assert code == 0 and pack.is_file()
    assert stat.S_IMODE(os.stat(pack).st_mode) == 0o600
    assert "PASS" in out and "photo" in out and "sha256" in out
    assert SENTINEL not in out + err
    d = json.loads(pack.read_text(encoding="utf-8"))
    assert set(d) == {"identity", "photo_b64"} and d["identity"]["full_name"] == SENTINEL
    assert base64.b64decode(d["photo_b64"]).startswith(b"\x89PNG")


def test_pack_refuses_an_invalid_identity_without_echo(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"full_name": SENTINEL, "email": "nope"}), encoding="utf-8")
    code, out, err = run(["pack", "--identity", str(bad), "--out", str(tmp_path / "p.json")], capsys)
    assert code == 1 and "FAIL" in out and SENTINEL not in out + err
    assert not (tmp_path / "p.json").exists()


def test_import_stores_version_and_prints_only_ids_sizes_hashes(env, tmp_path, capsys):
    fresh_backup(env[1])
    _, _, _, pack = make_pack(tmp_path, capsys)
    code, out, err = run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    assert code == 0, (out, err)
    assert "PASS" in out and "version 1" in out and "sha256" in out
    assert SENTINEL not in out + err
    store = JobStorage(env[0])
    row = store.get_cv_identity()
    assert row["version"] == 1 and row["content"]["full_name"] == SENTINEL
    assert store.get_cv_identity_photo().startswith(b"\x89PNG")


def test_reimport_bumps_the_version(env, tmp_path, capsys):
    fresh_backup(env[1])
    _, _, _, pack = make_pack(tmp_path, capsys)
    run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    code, out, _ = run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    assert code == 0 and "version 2" in out


def test_import_refused_without_a_fresh_backup(env, tmp_path, capsys):
    _, _, _, pack = make_pack(tmp_path, capsys)
    code, out, _ = run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    assert code == 2 and "REFUSED" in out and "backup" in out
    fresh_backup(env[1], age_minutes=90)
    code, out, _ = run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    assert code == 2
    assert JobStorage(env[0]).get_cv_identity() is None


def test_import_malformed_pack_does_not_echo_it(env, capsys):
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), capsys, stdin=("{" + SENTINEL).encode())
    assert code == 1 and "FAIL" in out and SENTINEL not in out + err
    code, out, err = run(["import", "-"] + base(env), capsys,
                         stdin=json.dumps({"identity": {"full_name": SENTINEL}, "photo_b64": "x"}).encode())
    assert code == 1 and SENTINEL not in out + err
    assert JobStorage(env[0]).get_cv_identity() is None


def test_show_prints_version_sizes_hashes_only(env, tmp_path, capsys):
    fresh_backup(env[1])
    code, out, _ = run(["show"] + base(env), capsys)
    assert code == 1 and "no CV identity" in out
    _, _, _, pack = make_pack(tmp_path, capsys)
    run(["import", "-"] + base(env), capsys, stdin=pack.read_bytes())
    code, out, err = run(["show"] + base(env), capsys)
    row = JobStorage(env[0]).get_cv_identity()
    assert code == 0 and "version=1" in out and row["content_sha256"] in out
    assert SENTINEL not in out + err and ci.validate(row["content"]) == []
