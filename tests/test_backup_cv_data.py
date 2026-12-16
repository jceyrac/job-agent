"""The deploy backup covers the CV data (spec 054, T025; cto C5): the checkpointer DB, cv_outputs/
and cv_versions/ are in; the page-image cache (pages/) is out because it is rebuildable."""
import json
import os
import sqlite3
import tarfile

from scripts import backup_db


def _db(path):
    c = sqlite3.connect(path)
    for t in backup_db.CORE_TABLES:
        c.execute(f'CREATE TABLE "{t}" (id INTEGER)')
    c.commit()
    c.close()


def _make(tmp_path, with_cv=True):
    data = tmp_path / "data"
    data.mkdir()
    _db(str(data / "jobs.db"))
    ck = sqlite3.connect(str(data / "cv_agent_checkpoints.sqlite"))
    ck.execute("CREATE TABLE checkpoints (id INTEGER)")
    ck.commit()
    ck.close()
    if with_cv:
        (data / "cv_outputs" / "Acme - PM").mkdir(parents=True)
        (data / "cv_outputs" / "Acme - PM" / "cv.pdf").write_bytes(b"%PDF-output")
        v = data / "cv_versions" / "u1" / "j1" / "v1"
        (v / "pages").mkdir(parents=True)
        (v / "cv.pdf").write_bytes(b"%PDF-version")
        (v / "review.json").write_text("{}", encoding="utf-8")
        (v / "pages" / "p-1.png").write_bytes(b"PNG-cache")
    return data


def _run(data, tmp_path):
    out = tmp_path / "backups"
    code = backup_db.main(["--db", str(data / "jobs.db"), "--backup-dir", str(out), "--ref", "t"])
    return code, out


def _tar_names(out):
    tars = [f for f in os.listdir(out) if f.startswith("cv_files_") and f.endswith(".tar.gz")]
    assert len(tars) == 1, tars
    with tarfile.open(os.path.join(out, tars[0])) as t:
        return tars[0], sorted(t.getnames())


def test_backup_includes_outputs_and_versions_and_excludes_the_page_cache(tmp_path):
    data = _make(tmp_path)
    code, out = _run(data, tmp_path)
    assert code == 0
    _, names = _tar_names(out)
    assert "cv_outputs/Acme - PM/cv.pdf" in names
    assert "cv_versions/u1/j1/v1/cv.pdf" in names and "cv_versions/u1/j1/v1/review.json" in names
    assert not any("/pages/" in n or n.endswith("/pages") for n in names)
    assert not any(n.endswith("p-1.png") for n in names)


def test_backup_still_has_the_two_databases_and_records_the_cv_archive_in_the_manifest(tmp_path):
    data = _make(tmp_path)
    _, out = _run(data, tmp_path)
    files = os.listdir(out)
    assert any(f.startswith("jobs_") and f.endswith(".db") for f in files)
    assert any(f.startswith("cv_agent_checkpoints_") for f in files)
    manifest = json.load(open(os.path.join(out, next(f for f in files if f.startswith("manifest_")))))
    cv = manifest["files"]["cv_files"]
    tar_name, _ = _tar_names(out)
    assert cv["path"] == tar_name and cv["size_bytes"] > 0 and cv["file_count"] == 3


def test_a_backup_with_the_cv_directories_absent_still_succeeds(tmp_path):
    data = _make(tmp_path, with_cv=False)
    code, out = _run(data, tmp_path)
    assert code == 0
    assert not any(f.startswith("cv_files_") for f in os.listdir(out))
    manifest = json.load(open(os.path.join(out, next(f for f in os.listdir(out) if f.startswith("manifest_")))))
    assert manifest["files"]["cv_files"] is None


def test_the_archive_is_pruned_with_its_backup_set(tmp_path):
    data = _make(tmp_path)
    out = tmp_path / "backups"
    out.mkdir()
    for stem in ("20260101_000000", "20260102_000000", "20260103_000000"):
        for name in (f"jobs_{stem}.db", f"cv_files_{stem}.tar.gz", f"manifest_{stem}.json"):
            (out / name).write_bytes(b"x")
    backup_db.prune_backups(str(out), keep=1)
    left = sorted(os.listdir(out))
    assert left == ["cv_files_20260103_000000.tar.gz", "jobs_20260103_000000.db", "manifest_20260103_000000.json"]
    assert data.exists()
