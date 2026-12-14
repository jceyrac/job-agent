"""Regression: `description_md` must survive the API ingest path end to end.

Bug (spec 050 on prod, ingest_via_api on): `core/scrape.py::_posting_payload`
dropped `description_md`, so no API-ingested job had it. Also covers the upsert
rule: fill `description_md` when the stored value is NULL, never overwrite a
non-empty one.
"""
from __future__ import annotations

import pandas as pd

from core.scrape import _posting_payload
from core.scrapers.boards._jobspy_helpers import dataframe_to_postings
from core.storage import JobStorage

MD = "## Responsibilities\n- Own the roadmap\n- Ship weekly\n\n## Requirements\n- 5 years of product work"


def _df(description=MD):
    return pd.DataFrame([{
        "job_url": "https://ch.indeed.com/viewjob?jk=abc123def456",
        "title": "Senior Product Manager",
        "company": "Acme AG",
        "location": "Zurich, CH",
        "description": description,
        "date_posted": None,
        "is_remote": False,
    }])


def test_posting_payload_carries_description_md():
    job = dataframe_to_postings(_df(), source="Indeed")[0]
    payload = _posting_payload(job)
    assert payload["description_md"] == MD
    assert payload["description"] and "##" not in payload["description"]


def test_e2e_dataframe_to_api_to_db_and_sections(api_env):
    job = dataframe_to_postings(_df(), source="Indeed")[0]
    headers = {"Authorization": f"Bearer {api_env.make_token(['ingest', 'read:me'])}"}

    r = api_env.client.post("/v1/ingest/batch", json=[_posting_payload(job)], headers=headers)
    assert r.status_code == 200, r.text
    jid = r.json()["outcomes"][0]["job_id"]

    assert api_env.db.get_job_for_prepare(jid)["description_md"] == MD

    api_env.db.set_config("job_sections_enabled", "on")
    d = api_env.client.get(f"/v1/me/jobs/{jid}", headers=headers)
    assert d.status_code == 200, d.text
    body = d.json()
    assert body["job"]["description_md"] == MD
    assert body["sections"], "sections must be computed from the stored description_md"


def _posting(**over):
    p = {"source": "Indeed", "title": "PM", "company": "Acme",
         "url": "https://example.com/j/1", "location": "Zurich",
         "description": "flat text"}
    p.update(over)
    return p


def _md(db, jid):
    return db.get_job_for_prepare(jid)["description_md"]


def test_upsert_fills_null_description_md(tmp_path):
    db = JobStorage(str(tmp_path / "t.db"))
    jid = db.ingest_batch([_posting()])["outcomes"][0]["job_id"]
    assert _md(db, jid) is None
    db.ingest_batch([_posting(description_md="## A\n- b")])
    assert _md(db, jid) == "## A\n- b"


def test_upsert_never_overwrites_non_empty_description_md(tmp_path):
    db = JobStorage(str(tmp_path / "t.db"))
    jid = db.ingest_batch([_posting(description_md="## First\n- one")])["outcomes"][0]["job_id"]
    db.ingest_batch([_posting(description_md="## Second\n- two")])
    assert _md(db, jid) == "## First\n- one"


def test_upsert_incoming_null_keeps_stored(tmp_path):
    db = JobStorage(str(tmp_path / "t.db"))
    jid = db.ingest_batch([_posting(description_md="## First\n- one")])["outcomes"][0]["job_id"]
    db.ingest_batch([_posting()])
    assert _md(db, jid) == "## First\n- one"
