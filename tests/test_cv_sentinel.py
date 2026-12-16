"""SC-004: a sentinel in every kind of private text never reaches an output surface (spec 054, T031).

Private text = the master CV, the job description, the directions, the revision notes and the CV
identity. Output surfaces = task events, ``tasks.error``, ``application_runs.error``, log records,
the driver's printed lines and ``CV_EVENT`` lines. Runs the REAL driver in-process (stubbed LLM and
renderer) through a prepare, a failure and a resume, plus the runner around a fake driver.
"""
from __future__ import annotations

import json
import logging

import pytest

import cv_flow as F
from core import cv_runner, master_cv as mc
from core.cv_agent import driver, renderer
from core.storage import JobStorage

SENT = "SENTINEL-054-PRIVATE-TEXT"


@pytest.fixture
def flow(monkeypatch, tmp_path):
    api = F.install(monkeypatch, tmp_path)
    api.job["description"] = f"We need a PM. {SENT}-description"
    master = F.load("master_cv", "legacy_master.json")
    master["profile"] = f"Profile {SENT}-master"
    (tmp_path / "cv_data_master.json").write_text(mc.canonical_dumps(master), encoding="utf-8")
    api.identity = dict(api.identity, full_name=f"Alex {SENT}-identity")
    yield api, tmp_path
    F.teardown()


def surfaces(capsys, caplog):
    out = capsys.readouterr()
    return out.out + out.err + "\n".join(r.getMessage() for r in caplog.records)


def test_driver_output_never_carries_private_text(flow, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    code = driver.run_segment("s1", "prepare", {"job_id": F.JOB_ID, "directions": f"{SENT}-directions"})
    assert code == 0
    assert SENT not in surfaces(capsys, caplog)
    code = driver.run_segment("s1", "resume", {"job_id": F.JOB_ID,
                                               "decision": {"kind": "revise", "notes": f"{SENT}-notes"}})
    assert code == 0
    assert SENT not in surfaces(capsys, caplog)


def test_a_failure_never_carries_private_text(flow, capsys, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)

    def boom(*a, **k):
        raise RuntimeError(f"{SENT}-in-exception")
    monkeypatch.setattr(renderer.subprocess, "run", boom)
    code = driver.run_segment("s2", "prepare", {"job_id": F.JOB_ID, "directions": f"{SENT}-directions"})
    assert code == 1
    text = surfaces(capsys, caplog)
    assert SENT not in text and "Traceback" not in text


def test_the_api_error_text_of_a_failed_call_is_not_echoed(flow, capsys, monkeypatch):
    from core.cv_agent import api_client
    flow[0].get_job = lambda job_id: (_ for _ in ()).throw(
        api_client.ApiError("the server refused the request", kind="http", status=500))
    driver.run_segment("s3", "prepare", {"job_id": F.JOB_ID})
    assert SENT not in capsys.readouterr().out


def test_the_runner_stores_no_private_text_in_events_or_errors(tmp_path, monkeypatch, caplog):
    """A fake driver that tries to leak: only control lines and progress lines are stored."""
    import sys
    from test_cv_runner import FAKE_DRIVER, new_run, JOB
    from core.worker import _WorkerState, _poll_once
    from core.tasks import CV_TASK_TYPES
    caplog.set_level(logging.DEBUG)
    leak = FAKE_DRIVER + f'''
    print("a library line with {SENT}-library")
    print("CV_EVENT not-json {SENT}-garbled")
    '''
    path = str(tmp_path / "r.db")
    JobStorage(path)
    db = JobStorage(path)
    user = JobStorage(path, user_id=db.user_id)
    script = tmp_path / "d.py"
    script.write_text(FAKE_DRIVER.replace('elif sc == "done"', f'elif sc == "leak": print("lib {SENT}-lib"); '
                                          f'print("CV_EVENT nope {SENT}-garbled"); ev(type="error", message="ApiError: plain")\n    elif sc == "done"'),
                      encoding="utf-8")
    monkeypatch.setenv("CV_FAKE_SCENARIO", "leak")
    monkeypatch.setattr(cv_runner, "data_root", lambda: str(tmp_path / "vol"))
    user.import_master_cv(mc.from_legacy(F.load("master_cv", "legacy_master.json")))
    user.import_cv_identity(F.load("cv_identity", "identity.json"), F.photo_bytes())
    run = user.create_application_run(JOB, directions=f"{SENT}-directions")
    task = user.enqueue_task("cv_prepare", {"run_id": run["id"]})
    _poll_once(db, _WorkerState(), argv=[sys.executable, str(script), "--run", run["id"], "--mode", "prepare"],
               timeout=None, types=CV_TASK_TYPES, heartbeat_interval=0.2)
    blob = json.dumps(user.get_task_events(task["id"])) + json.dumps(user.get_task(task["id"]), default=str) \
        + json.dumps(user.get_application_run(run["id"]), default=str).replace(f"{SENT}-directions", "") \
        + "\n".join(r.getMessage() for r in caplog.records)
    assert SENT not in blob
