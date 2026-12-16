"""CV task types and the claim filter (spec 054, T019): two consumers, one queue."""
import sys

import pytest

from core.storage import JobStorage
from core.tasks import CV_TASK_TYPES, TASK_TIMEOUTS, TASK_TYPES, command_for
from core.worker import _WorkerState, _poll_once


@pytest.fixture
def db(tmp_path):
    d = JobStorage(str(tmp_path / "t.db"), user_id="user-a")
    return d


def _run(db, job="job1"):
    return db.create_application_run(job)["id"]


def test_types_and_timeouts():
    assert CV_TASK_TYPES == ("cv_prepare", "cv_resume")
    for t in CV_TASK_TYPES:
        assert t in TASK_TYPES and TASK_TIMEOUTS[t] == 20 * 60


def test_command_for_maps_to_the_driver_module():
    assert command_for("cv_prepare", {"run_id": "r1"}) == [
        sys.executable, "-u", "-m", "core.cv_agent.driver", "--run", "r1", "--mode", "prepare"]
    assert command_for("cv_resume", {"run_id": "r1"}) == [
        sys.executable, "-u", "-m", "core.cv_agent.driver", "--run", "r1", "--mode", "resume"]


def test_params_are_run_id_only(db):
    rid = _run(db)
    t = db.enqueue_task("cv_prepare", {"run_id": rid})
    assert t["type"] == "cv_prepare" and t["params"] == {"run_id": rid}
    with pytest.raises(ValueError):
        db.enqueue_task("cv_prepare", {})
    with pytest.raises(ValueError):
        db.enqueue_task("cv_prepare", {"run_id": rid, "directions": "sneaky text"})
    with pytest.raises(ValueError):
        db.enqueue_task("cv_resume", {"run_id": "no-such-run"})


def test_claim_without_types_is_unchanged(db):
    rid = _run(db)
    a = db.enqueue_task("scrape", {})
    b = db.enqueue_task("cv_prepare", {"run_id": rid})
    first = db.claim_next_task()
    assert first["id"] == a["id"]            # oldest first, every type
    assert db.claim_next_task()["id"] == b["id"]
    assert db.claim_next_task() is None


def test_claim_with_types_claims_only_those(db):
    rid = _run(db)
    s = db.enqueue_task("scrape", {})
    c = db.enqueue_task("cv_prepare", {"run_id": rid})
    assert db.claim_next_task(types=CV_TASK_TYPES)["id"] == c["id"]
    assert db.claim_next_task(types=CV_TASK_TYPES) is None      # the scrape is not its
    other = tuple(t for t in TASK_TYPES if t not in CV_TASK_TYPES)
    assert db.claim_next_task(types=other)["id"] == s["id"]


def test_has_queued_task_honours_types(db):
    rid = _run(db)
    db.enqueue_task("cv_prepare", {"run_id": rid})
    assert db.has_queued_task() is True
    assert db.has_queued_task(types=CV_TASK_TYPES) is True
    assert db.has_queued_task(types=("scrape", "score")) is False


def test_recover_interrupted_only_touches_its_own_types(db):
    rid = _run(db)
    c = db.enqueue_task("cv_prepare", {"run_id": rid})
    s = db.enqueue_task("scrape", {})
    db.claim_next_task(types=CV_TASK_TYPES)
    db.claim_next_task(types=("scrape",))
    other = tuple(t for t in TASK_TYPES if t not in CV_TASK_TYPES)
    db.recover_interrupted(types=other)                     # the worker restarts
    assert db.get_task(c["id"])["status"] == "running"      # the runner's task is untouched
    assert db.get_task(s["id"])["status"] == "failed"
    db.recover_interrupted(types=CV_TASK_TYPES)             # the runner restarts
    assert db.get_task(c["id"])["status"] == "failed"
    assert db.get_task(c["id"])["error"] == "interrupted"


def test_the_default_worker_never_claims_cv_tasks(db):
    rid = _run(db)
    c = db.enqueue_task("cv_prepare", {"run_id": rid})
    state = _WorkerState()
    ran = _poll_once(db, state, argv=[sys.executable, "-c", "pass"])
    assert ran is None and db.get_task(c["id"])["status"] == "queued"


def test_worker_main_defaults_exclude_cv_types():
    from core import worker
    assert set(worker.default_types()) == set(TASK_TYPES) - set(CV_TASK_TYPES)
    assert worker.parse_types("cv_prepare,cv_resume") == ("cv_prepare", "cv_resume")
    with pytest.raises(ValueError):
        worker.parse_types("cv_prepare,rm_rf")


# ── the generic tasks API never exposes the internal cv tasks ───────────────

def test_generic_tasks_api_hides_cv_tasks(api_env):
    h = {"Authorization": f"Bearer {api_env.make_token(['read:me', 'tasks:run'])}"}
    rid = api_env.db.create_application_run("job1")["id"]
    t = api_env.db.enqueue_task("cv_prepare", {"run_id": rid})
    s = api_env.db.enqueue_task("scrape", {})
    listing = api_env.client.get("/v1/me/tasks", headers=h).json()
    assert [i["id"] for i in listing["items"]] == [s["id"]] and listing["total"] == 1
    assert api_env.client.get(f"/v1/me/tasks/{t['id']}", headers=h).status_code == 404
    assert api_env.client.get(f"/v1/me/tasks/{t['id']}/events", headers=h).status_code == 404
    assert api_env.client.post(f"/v1/me/tasks/{t['id']}/cancel", headers=h).status_code == 404
    r = api_env.client.post("/v1/me/tasks", headers=h, json={"type": "cv_prepare", "params": {"run_id": rid}})
    assert r.status_code == 422
