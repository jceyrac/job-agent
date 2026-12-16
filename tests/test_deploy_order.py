"""deploy.sh order: backup -> stop writers -> migrate (the image's storage init) -> drift audit -> switch.

An additive schema change (a new table or column in SCHEMA) is flagged by the drift
audit until the new image's storage init has run. So the init must run, with the writers
stopped and a backup taken, BEFORE the audit gate; never by hand on prod (052 deploy).
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys

from core.storage import JobStorage

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPLOY = open(os.path.join(REPO_ROOT, "scripts", "deploy.sh")).read()


def _at(needle: str, start: int = 0) -> int:
    i = DEPLOY.find(needle, start)
    assert i >= 0, f"deploy.sh lacks: {needle}"
    return i


def test_deploy_order_is_backup_stop_migrate_audit_switch():
    backup = _at("backup_db.py")
    build = _at("docker compose build")
    stop = _at("docker compose stop worker agent")
    init = _at("scripts.storage_init")
    audit = _at("scripts.schema_drift_audit")
    up = _at("docker compose up -d tracker")
    assert backup < build < stop < init < audit < up


def test_every_audit_comes_after_the_storage_init():
    init = _at("scripts.storage_init")
    audits = [i for i in range(len(DEPLOY)) if DEPLOY.startswith("scripts.schema_drift_audit", i)]
    assert audits and all(a > init for a in audits)


def test_no_inline_schema_change_left_in_the_script():
    assert "ALTER TABLE" not in DEPLOY          # the init owns every additive change


def _pre_052_copy(tmp_path) -> str:
    path = str(tmp_path / "pre052.db")
    JobStorage(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE master_cv_versions")
    conn.execute("ALTER TABLE job_applications DROP COLUMN master_version")
    conn.execute("INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
                 "VALUES ('j1', 'Title', 'Co', 's', '2026-01-01', '2026-01-01')")
    conn.commit()
    conn.close()
    return path


def _py(*args):
    return subprocess.run([sys.executable, "-m", *args], cwd=REPO_ROOT, capture_output=True, text=True)


def test_the_order_on_a_pre_052_db_copy_clears_the_audit(tmp_path):
    path = _pre_052_copy(tmp_path)
    before = _py("scripts.schema_drift_audit", "--db", path)
    assert before.returncode == 1                                   # the gate that stopped the 052 deploy
    assert "master_cv_versions: missing_table" in before.stdout
    assert "job_applications.master_version: missing_column" in before.stdout
    init = _py("scripts.storage_init", "--db", path)                # migrate
    assert init.returncode == 0, init.stderr
    after = _py("scripts.schema_drift_audit", "--db", path)         # audit
    assert after.returncode == 0, after.stdout
    assert "no schema drift" in after.stdout
    assert _py("scripts.storage_init", "--db", path).returncode == 0   # idempotent


def test_storage_init_refuses_a_missing_db_instead_of_creating_one(tmp_path):
    p = _py("scripts.storage_init", "--db", str(tmp_path / "nope.db"))
    assert p.returncode == 2
    assert not (tmp_path / "nope.db").exists()


# ── spec 054: the cv-runner joins the order ─────────────────────────────────

def test_cv_runner_is_built_by_name_stopped_with_the_writers_and_started_last():
    build = _at("docker compose build --build-arg")
    assert "cv-runner" in DEPLOY[build:DEPLOY.index("\n", build)]
    stop = _at("docker compose stop worker agent cv-runner")
    init = _at("scripts.storage_init")
    assert stop < init                                   # it writes the DB and checkpointer: stopped before the migration
    worker_up = _at("docker compose up -d worker")
    runner_up = _at("docker compose up -d cv-runner")
    assert worker_up < runner_up < _at("docker compose ps")


def test_the_order_on_a_pre_054_db_copy_clears_the_audit(tmp_path):
    path = str(tmp_path / "pre054.db")
    JobStorage(path)
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE application_runs")
    conn.execute("DROP TABLE application_versions")
    conn.execute("DROP TABLE cv_identity")
    conn.execute("ALTER TABLE job_applications DROP COLUMN approved_version")
    conn.execute("INSERT INTO jobs (id, title, company, source, first_seen, last_seen) "
                 "VALUES ('j1', 'Title', 'Co', 's', '2026-01-01', '2026-01-01')")
    conn.commit()
    conn.close()
    before = _py("scripts.schema_drift_audit", "--db", path)
    assert before.returncode == 1
    assert "application_runs: missing_table" in before.stdout
    assert "job_applications.approved_version: missing_column" in before.stdout
    assert _py("scripts.storage_init", "--db", path).returncode == 0
    after = _py("scripts.schema_drift_audit", "--db", path)
    assert after.returncode == 0, after.stdout
    assert _py("scripts.storage_init", "--db", path).returncode == 0
