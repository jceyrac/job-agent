"""Greenhouse backfill uses the board API, not the public page (spec 050 fix)."""
from __future__ import annotations

from scripts.backfill_description_md import _fetch_greenhouse, _gh_job_id


def test_gh_job_id_from_query():
    assert _gh_job_id("https://www.brex.com/careers/8959595002?gh_jid=8959595002") == "8959595002"


def test_gh_job_id_from_path():
    assert _gh_job_id("https://boards.greenhouse.io/brex/jobs/12345") == "12345"


def test_fetch_greenhouse_uses_board_api_and_unescapes(monkeypatch, tmp_path):
    import html as html_lib
    import json
    import sqlite3

    conn = sqlite3.connect(str(tmp_path / "t.db"))
    conn.execute("CREATE TABLE companies (id INTEGER PRIMARY KEY, ats_identifier TEXT)")
    conn.execute("INSERT INTO companies VALUES (1, 'brex')")
    conn.commit()

    calls: dict = {}

    def fake_fetch(url: str) -> str:
        calls["url"] = url
        return json.dumps({"content": html_lib.escape("<p><strong>Why join us</strong></p>")})

    monkeypatch.setattr("scripts.backfill_description_md._fetch_url", fake_fetch)

    out = _fetch_greenhouse("8959595002", 1, conn)
    assert calls["url"] == "https://boards-api.greenhouse.io/v1/boards/brex/jobs/8959595002?content=true"
    assert out == "<p><strong>Why join us</strong></p>"  # unescaped, ready for html_to_markdown
