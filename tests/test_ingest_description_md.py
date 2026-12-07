"""K2/T012 — `description_md` flows through ingest (direct + API), optional."""
from __future__ import annotations


def _body(**over):
    b = {
        "source": "test",
        "title": "Senior PM",
        "company": "Acme",
        "url": "https://example.com/job",
        "location": "Remote",
        "description": "flattened text",
    }
    b.update(over)
    return b


def test_ingest_batch_stores_description_md(tmp_path):
    from core.storage import JobStorage

    db = JobStorage(str(tmp_path / "t.db"))
    result = db.ingest_batch([_body(description_md="## Responsibilities\n- Ship")])
    assert result["new"] == 1
    jid = result["outcomes"][0]["job_id"]

    job = db.get_job_for_prepare(jid)
    assert job["description_md"] == "## Responsibilities\n- Ship"
    assert job["description"] == "flattened text"  # unchanged


def test_ingest_batch_without_description_md(tmp_path):
    from core.storage import JobStorage

    db = JobStorage(str(tmp_path / "t.db"))
    result = db.ingest_batch([_body()])
    assert result["new"] == 1
    jid = result["outcomes"][0]["job_id"]
    job = db.get_job_for_prepare(jid)
    assert job["description_md"] is None
    assert job["description"] == "flattened text"


def test_ingest_api_with_and_without_description_md(api_env):
    tok = api_env.make_token(["ingest"])
    headers = {"Authorization": f"Bearer {tok}"}
    r = api_env.client.post("/v1/ingest/batch", json=[
        _body(title="PM With", url="https://example.com/with-md",
              description_md="## Responsibilities\n- Ship"),
        _body(title="PM Without", url="https://example.com/without-md"),
    ], headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["new"] == 2

    jid_with = body["outcomes"][0]["job_id"]
    jid_without = body["outcomes"][1]["job_id"]
    assert api_env.db.get_job_for_prepare(jid_with)["description_md"] == "## Responsibilities\n- Ship"
    assert api_env.db.get_job_for_prepare(jid_without)["description_md"] is None
