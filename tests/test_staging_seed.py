"""Staging seed (spec 054, T036): LinkedIn off, flag on, synthetic identity, master only if missing."""
import json
import os

from core import master_cv as mc
from core.storage import JobStorage
from scripts.dev import staging_seed

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def test_a_bare_copy_gets_everything_synthetic(tmp_path, capsys):
    path = str(tmp_path / "s.db")
    JobStorage(path)
    out = staging_seed.seed(path, FIX)
    db = JobStorage(path)
    assert out == {"linkedin": "false", "cv_prepare_enabled": "on", "identity_version": 1,
                   "master_version": 1, "master_imported_synthetic": True}
    assert db.get_cv_identity()["content"]["full_name"] == "Alex Example"
    assert db.get_cv_identity_photo()


def test_an_existing_master_is_kept(tmp_path):
    path = str(tmp_path / "s.db")
    db = JobStorage(path)
    legacy = json.load(open(os.path.join(FIX, "master_cv", "legacy_master.json"), encoding="utf-8"))
    db.import_master_cv(mc.from_legacy(legacy))
    out = staging_seed.seed(path, FIX)
    assert out["master_imported_synthetic"] is False and out["master_version"] == 1
    assert len(db.list_master_cv_versions()) == 1


def test_it_prints_ids_and_flags_only(tmp_path, capsys):
    path = str(tmp_path / "s.db")
    JobStorage(path)
    assert staging_seed.main(["--fixtures", FIX, "--db", path]) == 0
    text = capsys.readouterr().out
    assert "Alex" not in text and "example.test" not in text and "identity_version=1" in text
