"""K3/K6/T015 — GET /v1/me/jobs/{id} computes typed sections + key facts on read."""
from __future__ import annotations

MD = (
    "## Responsibilities\n- Ship the roadmap\n\n"
    "## Requirements\n- 5 years PM\n\n"
    "Compensation: CHF 120k–160k. Fluent in English."
)


def _seed_job(db) -> str:
    result = db.ingest_batch([{
        "source": "test", "title": "PM", "company": "Acme",
        "url": "https://example.com/sections", "description": "flat",
        "description_md": MD,
    }])
    return result["outcomes"][0]["job_id"]


def test_job_detail_returns_sections_and_key_facts(api_env):
    tok = api_env.make_token(["read:me"])
    headers = {"Authorization": f"Bearer {tok}"}
    api_env.db.set_config("job_sections_enabled", "on")
    jid = _seed_job(api_env.db)

    r = api_env.client.get(f"/v1/me/jobs/{jid}", headers=headers)
    assert r.status_code == 200
    data = r.json()

    assert data["sections"] is not None
    assert "Ship the roadmap" in data["sections"]["responsibilities"]
    assert "5 years PM" in data["sections"]["requirements"]
    assert data["key_facts"] is not None
    assert data["key_facts"]["salary_range"] == "CHF 120k–160k"
    assert "english" in data["key_facts"]["languages"]


def test_job_detail_flag_off_returns_no_sections(api_env):
    tok = api_env.make_token(["read:me"])
    headers = {"Authorization": f"Bearer {tok}"}
    api_env.db.set_config("job_sections_enabled", "off")
    jid = _seed_job(api_env.db)

    r = api_env.client.get(f"/v1/me/jobs/{jid}", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["sections"] is None
    assert data["key_facts"] is None


def test_job_detail_flat_source_gated_by_flat_split(api_env):
    tok = api_env.make_token(["read:me"])
    headers = {"Authorization": f"Bearer {tok}"}
    api_env.db.set_config("job_sections_enabled", "on")
    api_env.db.set_config("flat_split_enabled", "off")
    # A job with no description_md (flat text only), with a fact to extract.
    result = api_env.db.ingest_batch([{
        "source": "test", "title": "PM", "company": "Acme",
        "url": "https://example.com/flat",
        "description": "Requirements: 5 years. Compensation: CHF 120k–160k.",
    }])
    jid = result["outcomes"][0]["job_id"]

    r = api_env.client.get(f"/v1/me/jobs/{jid}", headers=headers)
    data = r.json()
    assert data["sections"] is None  # flat_split_enabled off → raw fallback
    assert data["key_facts"]["salary_range"] == "CHF 120k–160k"  # facts still extracted
