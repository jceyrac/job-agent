"""One-time import script (spec 052, T009; cto S1, S3; evals A2)."""

import io
import json
import os
import time

import pytest

from core import master_cv as mc
from core.storage import JobStorage
from scripts import master_cv as script

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")
SENTINEL = "SENTINEL-052"


@pytest.fixture
def legacy_bytes():
    with open(FIXTURE, "rb") as f:
        return f.read()


@pytest.fixture
def env(tmp_path):
    db = str(tmp_path / "s.db")
    JobStorage(db)
    backups = tmp_path / "backups"
    backups.mkdir()
    return db, backups


def fresh_backup(backups, age_minutes=0):
    p = backups / "jobs_20261214_224814.db"
    p.write_bytes(b"x")
    t = time.time() - age_minutes * 60
    os.utime(p, (t, t))
    return p


def run(argv, stdin, capsys):
    code = script.main(argv, stdin=io.BytesIO(stdin))
    out = capsys.readouterr()
    return code, out.out, out.err


def base(env):
    db, backups = env
    return ["--db", db, "--backup-dir", str(backups)]


def test_import_ok_prints_report_hashes_and_pass(env, legacy_bytes, capsys):
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 0, (out, err)
    assert "PASS" in out and "version 1" in out
    # S3: the per-rule report is printed, every rule at 0 for the clean fixture
    for rule in mc.IMPORT_RULES:
        assert f"{rule}=0" in out
    legacy = json.loads(legacy_bytes)
    assert mc.sha256_text(mc.canonical_dumps(legacy)) in out          # input hash equals export hash
    assert "roles=6" in out and "optional_roles=3" in out and "competencies=7" in out
    row = JobStorage(env[0]).get_master_cv()
    assert row["version"] == 1 and row["author"] == "migration"


def test_import_never_prints_master_text(env, legacy_bytes, capsys):
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 0
    blob = out + err
    assert SENTINEL not in blob and "Role Title 1" not in blob and "Synthetic" not in blob


def test_import_report_counts_rules_the_legacy_master_would_fail(env, legacy_bytes, capsys):
    legacy = json.loads(legacy_bytes)
    legacy["profile"] = f"x — y {SENTINEL}"
    legacy["roles"][0]["dates"] = "bad dates"
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), json.dumps(legacy).encode(), capsys)
    assert code == 0                                    # report only, never blocking (S3)
    assert "em_dash=1" in out and "dates=1" in out and "spaced_dash" not in out
    assert SENTINEL not in out + err


def test_year_only_range_is_not_reported_as_a_dates_failure(env, legacy_bytes, capsys):
    legacy = json.loads(legacy_bytes)
    legacy["roles"][0]["dates"] = "2024 – Present"
    legacy["roles"][1]["dates"] = "2022 – 2022"
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), json.dumps(legacy).encode(), capsys)
    assert code == 0 and "dates=0" in out


def test_second_import_is_refused(env, legacy_bytes, capsys):
    fresh_backup(env[1])
    assert run(["import", "-"] + base(env), legacy_bytes, capsys)[0] == 0
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 2 and "already" in (out + err).lower()
    assert len(JobStorage(env[0]).list_master_cv_versions()) == 1


def test_refuses_without_a_fresh_backup(env, legacy_bytes, capsys):
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 2 and "backup" in (out + err).lower()
    fresh_backup(env[1], age_minutes=90)                 # older than 1 hour
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 2 and "backup" in (out + err).lower()
    assert JobStorage(env[0]).get_master_cv() is None


def test_refuses_bad_json_and_orphan_keys_without_echoing_text(env, capsys):
    fresh_backup(env[1])
    code, out, err = run(["import", "-"] + base(env), b"not json " + SENTINEL.encode(), capsys)
    assert code == 1 and SENTINEL not in out + err
    legacy = json.load(open(FIXTURE, encoding="utf-8"))
    legacy["optional_bullets"][f"Ghost {SENTINEL}"] = ["x"]
    code, out, err = run(["import", "-"] + base(env), json.dumps(legacy).encode(), capsys)
    assert code == 1 and SENTINEL not in out + err
    assert JobStorage(env[0]).get_master_cv() is None


def test_parity_failure_stores_nothing(env, legacy_bytes, capsys, monkeypatch):
    fresh_backup(env[1])
    monkeypatch.setattr(script.master_cv, "to_legacy", lambda c: {"broken": True})
    code, out, err = run(["import", "-"] + base(env), legacy_bytes, capsys)
    assert code == 1 and "FAIL" in out
    assert JobStorage(env[0]).get_master_cv() is None


def test_show_and_export_hash_print_counts_and_hashes_only(env, legacy_bytes, capsys):
    fresh_backup(env[1])
    run(["import", "-"] + base(env), legacy_bytes, capsys)
    code, out, err = run(["show", "--db", env[0]], b"", capsys)
    assert code == 0 and "version=1" in out and "roles=6" in out and "export_sha256=" in out
    assert SENTINEL not in out and "Synthetic" not in out
    code, out, err = run(["export", "--sha256", "--db", env[0]], b"", capsys)
    assert code == 0 and out.strip() == mc.sha256_text(mc.canonical_dumps(json.loads(legacy_bytes)))


def test_show_without_a_master(env, capsys):
    code, out, err = run(["show", "--db", env[0]], b"", capsys)
    assert code == 1 and "no master" in (out + err).lower()


def test_script_never_enables_shell_tracing():
    src = open(script.__file__, encoding="utf-8").read()
    assert "set -x" not in src and "xtrace" not in src
