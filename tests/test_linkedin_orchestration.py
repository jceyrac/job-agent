"""Spec 051/057 — LinkedIn through the real orchestrator on both ingest paths.

C1 (CTO): one end-to-end test from a JobSpy-shaped listing + selective description
fetch, through the orchestrator's real payload builder, `POST /v1/ingest/batch`
and the DB. Plus the schedule state flow (no cooldown since 057), direct-vs-API identity and
backward compatibility with a plan that lacks the new fields. No network.
"""
from __future__ import annotations

import re
import types

import pytest

import core.scrape as scrape_mod
from core.scrapers.boards import linkedin as li
from core.scrapers.boards._linkedin_detail import DetailResult
from core.storage import JobStorage
from tests._linkedin_fakes import REFUSAL, jid, listing_df, url

from datetime import datetime, timedelta, timezone

OLD_DESC = "old known description"
OLD_SEEN = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(timespec="seconds")
KEYS = ("scraper.linkedin.last_run_date", "scraper.linkedin.cooldown", "scraper.linkedin.last_outcome")


class World:
    """Patches the LinkedIn scraper's I/O and records what it asked for."""

    def __init__(self, monkeypatch, listing_ns=(1, 2, 3), refuse_listing=False, refuse_details=False):
        self.listing_calls = 0
        self.detail_calls: list[str] = []
        self.listing_ns, self.refuse_listing, self.refuse_details = listing_ns, refuse_listing, refuse_details
        first = li.LINKEDIN_SEARCHES[0][:2]

        def fake_scrape(timeout, **kw):
            self.listing_calls += 1
            if self.refuse_listing:
                return listing_df([], error=REFUSAL)
            return listing_df(self.listing_ns) if (kw["search_term"], kw["location"]) == first else listing_df([])

        def fake_fetcher_factory(*a, **k):
            def fetch(job_id):
                self.detail_calls.append(job_id)
                if self.refuse_details:
                    return DetailResult("refused", None, 429, REFUSAL)
                return DetailResult("ok", f"## Responsibilities\n- Own roadmap {job_id}", 200)
            return fetch

        monkeypatch.setattr(li, "scrape_with_timeout", fake_scrape)
        monkeypatch.setattr(li, "JobspyDetailFetcher", fake_fetcher_factory)
        monkeypatch.setattr(li.time, "sleep", lambda *_: None)
        monkeypatch.setattr(scrape_mod.time, "sleep", lambda *_: None)
        monkeypatch.setattr(scrape_mod, "discover_scrapers", lambda: [li.LinkedInScraper])


def _seed(db, n=1, desc=OLD_DESC):
    db.ingest_batch([{"source": "LinkedIn", "title": f"Product Manager {n}", "company": f"Co{n}",
                      "url": url(n), "location": "Zurich", "description": desc}])
    with db._conn() as conn:
        conn.execute("UPDATE jobs SET last_seen = ? WHERE url = ?", (OLD_SEEN, url(n)))


def _scope(db):
    db.set_ingestion_scope(title_families=["product manager"], exclude=[], remote_or_hybrid=False,
                           search_locations=["Switzerland"], greenhouse_boards=[])


def _row(db, n):
    with db._conn() as conn:
        r = conn.execute("SELECT description, description_md, last_seen FROM jobs WHERE url = ?", (url(n),)).fetchone()
    return dict(r) if r else None


def _client_for(api_env):
    api_env.client.headers.update({"Authorization": f"Bearer {api_env.make_token(['ingest'])}"})
    client = scrape_mod._IngestClient(base_url="http://testserver", token="unused")
    client._client = api_env.client
    return client


def _run_direct(db):
    scrape_mod._run_broad_scrape(db, types.SimpleNamespace(id="p"))


def _run_api(client):
    scrape_mod._run_broad_scrape_via_api(client, client.get_plan())


# ── C1: end to end through the real payload builder and POST /v1/ingest/batch ─

def test_c1_listing_plus_selective_descriptions_end_to_end(api_env, monkeypatch):
    _scope(api_env.db)
    _seed(api_env.db, 1)                                   # known (has a description)
    w = World(monkeypatch, listing_ns=(1, 2, 3))
    _run_api(_client_for(api_env))

    assert w.detail_calls == [jid(2), jid(3)]              # known job: no description fetch
    known = _row(api_env.db, 1)
    assert known["description"] == OLD_DESC and known["description_md"] is None   # untouched
    assert known["last_seen"] > OLD_SEEN                        # refreshed
    for n in (2, 3):
        r = _row(api_env.db, n)
        assert r["description_md"].startswith("## Responsibilities") and f"roadmap {jid(n)}" in r["description_md"]
        assert r["description"] and "##" not in r["description"] and f"roadmap {jid(n)}" in r["description"]
    assert api_env.db.get_config(KEYS[0]) and api_env.db.get_config(KEYS[2]).startswith("completed")


# ── Both paths behave the same ──────────────────────────────────────────────

def _snapshot(db):
    with db._conn() as conn:
        rows = [tuple(r) for r in conn.execute(
            "SELECT url, title, description, description_md FROM jobs WHERE source = 'LinkedIn' ORDER BY url")]
    # pause_seconds is drawn from an unseeded RNG per run: compare its presence, not its value
    cfg = {k: re.sub(r"pause_seconds=[0-9.]+", "pause_seconds=<n>", db.get_config(k) or "") or None for k in KEYS}
    return rows, cfg


@pytest.mark.parametrize("scenario", ["completed", "stopped_listing", "stopped_details"])
def test_direct_and_api_paths_produce_the_same_postings_and_state(tmp_path, api_env, monkeypatch, scenario):
    kw = {"stopped_listing": {"refuse_listing": True}, "stopped_details": {"refuse_details": True}}.get(scenario, {})
    direct = JobStorage(str(tmp_path / "direct.db"))
    for db in (direct, api_env.db):
        _scope(db)
        _seed(db, 1)
    World(monkeypatch, **kw)
    _run_direct(direct)
    _run_api(_client_for(api_env))
    d_rows, d_cfg = _snapshot(direct)
    a_rows, a_cfg = _snapshot(api_env.db)
    assert d_rows == a_rows
    assert d_cfg == a_cfg
    expected = {"completed": "completed", "stopped_listing": "stopped_429", "stopped_details": "stopped_429"}[scenario]
    assert d_cfg[KEYS[2]].startswith(expected)


# ── Schedule: once a day, a stop costs only that run (057), both paths ───────

@pytest.fixture(params=["direct", "api"])
def runner(request, tmp_path, api_env):
    if request.param == "direct":
        db = JobStorage(str(tmp_path / "d.db"))
        _scope(db)
        return db, (lambda: _run_direct(db))
    _scope(api_env.db)
    client = _client_for(api_env)
    return api_env.db, (lambda: _run_api(client))


def test_a_stop_costs_only_that_run_and_never_emits_skipped_cooldown(runner, monkeypatch):
    db, run = runner
    w = World(monkeypatch, refuse_listing=True)
    run()                                                       # day D: refused 4 times on one request -> stop
    assert db.get_config(KEYS[1]) is None and w.listing_calls == 4
    assert db.get_config(KEYS[2]).startswith("stopped_429")
    run()                                                       # same day: already ran, nothing requested
    assert w.listing_calls == 4

    db.set_config(KEYS[0], "2000-01-01")                        # the next scheduled run: NOT skipped
    w.refuse_listing = False
    run()
    assert w.listing_calls > 4 and db.get_config(KEYS[2]).startswith("completed")
    assert not any("skipped_cooldown" in (db.get_config(k) or "") for k in KEYS)


def test_a_stale_cooldown_key_from_051_does_not_block_the_run(runner, monkeypatch):
    db, run = runner
    db.set_config(KEYS[1], "pending")
    db.set_config(KEYS[0], "2000-01-01")
    w = World(monkeypatch, listing_ns=())
    run()
    assert w.listing_calls == 29 and db.get_config(KEYS[1]) is None     # ran, and `completed` removed the leftover


def test_once_a_day_gate(runner, monkeypatch):
    db, run = runner
    w = World(monkeypatch, listing_ns=())
    run()
    n = w.listing_calls
    assert n == 29
    run()
    assert w.listing_calls == n                                 # second pipeline run of the day: skipped


def test_switch_off_changes_no_state_and_builds_no_scraper(api_env, monkeypatch):
    _scope(api_env.db)
    api_env.db.set_config("scraper.linkedin.enabled", "false")
    w = World(monkeypatch)
    _run_api(_client_for(api_env))
    assert w.listing_calls == 0 and all(api_env.db.get_config(k) is None for k in KEYS)


def test_plan_without_the_new_fields_means_run_and_nothing_known(api_env, monkeypatch):
    _scope(api_env.db)
    _seed(api_env.db, 1)
    w = World(monkeypatch)
    client = _client_for(api_env)
    plan = client.get_plan()
    plan.pop("known_urls"), plan.pop("source_schedule")         # an older server
    scrape_mod._run_broad_scrape_via_api(client, plan)
    assert w.listing_calls == 29
    assert sorted(w.detail_calls) == sorted([jid(1), jid(2), jid(3)])   # nothing known: all fetched
