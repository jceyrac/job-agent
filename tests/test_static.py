"""Tests for the static front mount (spec 046, FR-001 / FR-013)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from core.storage import JobStorage


@pytest.fixture
def static_env(tmp_path, monkeypatch):
    # A fake built bundle: index.html at the root + one asset.
    dist = tmp_path / "web" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>SPA shell</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('hi')", encoding="utf-8")
    monkeypatch.setenv("WEB_DIST", str(dist))

    path = str(tmp_path / "db.sqlite")
    db = JobStorage(path)  # migrate + default user
    db.set_config("web_front_enabled", "on")

    app = create_app()
    app.state.db_path = path
    client = TestClient(app)
    return client, db


def test_spa_serves_index(static_env):
    client, _ = static_env
    r = client.get("/")
    assert r.status_code == 200
    assert "SPA shell" in r.text


def test_spa_falls_back_on_deep_link(static_env):
    client, _ = static_env
    r = client.get("/jobs/abc")
    assert r.status_code == 200
    assert "SPA shell" in r.text


def test_static_assets_served(static_env):
    client, _ = static_env
    r = client.get("/assets/app.js")
    assert r.status_code == 200
    assert "console.log" in r.text


def test_flag_off_disables_front(static_env):
    client, db = static_env
    db.set_config("web_front_enabled", "off")
    r = client.get("/")
    assert r.status_code == 404


def test_api_paths_not_shadowed(static_env):
    client, _ = static_env
    # /v1/me needs auth; it must stay a JSON 401, not the SPA index.html.
    r = client.get("/v1/me")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/json")


def test_health_not_shadowed(static_env):
    client, _ = static_env
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
