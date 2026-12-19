"""A locked database must never kill a worker (spec 054, staging cv-runner crash).

Staging: ``sqlite3.OperationalError: database is locked`` in the cv-runner's heartbeat ended the
process and it stayed Exited. The heartbeat is a liveness signal, never a reason to die.
"""
import sqlite3

import pytest

from core import worker
from core.storage import JobStorage, swallow_busy


def test_connections_wait_longer_for_a_lock(tmp_path):
    db = JobStorage(str(tmp_path / "t.db"))
    with db._conn() as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000


def test_swallow_busy_logs_and_returns_false_on_a_locked_database(caplog):
    def boom():
        raise sqlite3.OperationalError("database is locked")
    assert swallow_busy("heartbeat", boom) is False
    assert "heartbeat" in caplog.text and "locked" in caplog.text
    assert swallow_busy("heartbeat", lambda: None) is True


def test_swallow_busy_does_not_hide_other_errors():
    def boom():
        raise ValueError("a real bug")
    with pytest.raises(ValueError):
        swallow_busy("heartbeat", boom)


def test_a_locked_database_does_not_kill_the_cv_runner_loop(tmp_path, monkeypatch):
    real = JobStorage(str(tmp_path / "t.db"))
    calls = {"beat": 0, "poll": 0, "recover": 0}

    class Flaky(JobStorage):
        def set_cv_worker_heartbeat(self, ts):
            calls["beat"] += 1
            if calls["beat"] <= 3:                       # the first three writes hit a lock
                raise sqlite3.OperationalError("database is locked")
            super().set_cv_worker_heartbeat(ts)

        def recover_interrupted(self, types=None):
            calls["recover"] += 1
            if calls["recover"] == 1:
                raise sqlite3.OperationalError("database is locked")
            super().recover_interrupted(types)

    db = Flaky(real.db_path)
    monkeypatch.setattr(worker, "JobStorage", lambda path: db)
    monkeypatch.setattr(worker, "HEARTBEAT_INTERVAL", 0.0)
    monkeypatch.setattr(worker.time, "sleep", lambda s: None)

    def poll(db_, state, types=None, **kw):
        calls["poll"] += 1
        if calls["poll"] == 2:
            raise sqlite3.OperationalError("database is locked")
        if calls["poll"] >= 6:
            state.stop = True
        return None
    monkeypatch.setattr(worker, "_poll_once", poll)

    worker.run_forever(worker.parse_types("cv_prepare,cv_resume"))   # returns: never raises

    assert calls["beat"] >= 4 and db.get_cv_worker_heartbeat() is not None   # retried until it landed
    assert calls["poll"] >= 6                                                # the loop kept going


def test_the_cv_runner_container_restarts_on_failure():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    staging = (root / "scripts" / "staging.sh").read_text()
    cv_block = staging[staging.index('docker run -d --name "$CV_CONTAINER"'):]
    assert "--restart unless-stopped" in cv_block.split("python -m core.worker")[0]
    compose = (root / "docker-compose.yml").read_text()
    block = compose[compose.index("  cv-runner:"):]
    block = block.split("\n  ", 1)[0] if False else block
    assert "restart: unless-stopped" in block.split("\nvolumes:")[0].split("\n  agent:")[0]


def test_the_staging_worker_restarts_on_failure_too():
    import pathlib
    staging = (pathlib.Path(__file__).resolve().parent.parent / "scripts" / "staging.sh").read_text()
    block = staging[staging.index('docker run -d --name "$WORKER_CONTAINER"'):].split("python -m core.worker")[0]
    assert "--restart unless-stopped" in block
