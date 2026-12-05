"""T003 — the graph must not regress the cv_agent (cto B1)."""
from fastapi.testclient import TestClient


def _headers(api_env):
    token = api_env.make_token(["read:me", "write:me"])
    return {"Authorization": f"Bearer {token}"}


def test_cv_agent_approve_writes_ready(api_env):
    # `new` job → `ready` is a system edge (not offered) but must be accepted.
    r = api_env.client.put(
        "/v1/me/jobs/job-2/status", json={"status": "ready"}, headers=_headers(api_env),
    )
    assert r.status_code == 200


def test_cv_agent_skip_writes_archived(api_env):
    # `new` job → `archived` is an offered edge; the analysis gate must pass.
    r = api_env.client.put(
        "/v1/me/jobs/job-2/status", json={"status": "archived"}, headers=_headers(api_env),
    )
    assert r.status_code == 200


def test_tracker_expire_is_accepted(api_env):
    # `new` job → `expired` is a system edge (tracker Expire button).
    r = api_env.client.put(
        "/v1/me/jobs/job-2/status", json={"status": "expired"}, headers=_headers(api_env),
    )
    assert r.status_code == 200


def test_client_reaches_app(api_env):
    assert isinstance(api_env.client, TestClient)
