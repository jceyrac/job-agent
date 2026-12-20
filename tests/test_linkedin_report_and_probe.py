"""Spec 057: report fields (US4), per-request log (evals E1), probe (CTO C2), purity."""
from __future__ import annotations

import pathlib
import re

import pytest

import core.scrape as scrape_mod
from api.schemas import SourceRunEvent
from core.scrapers.boards import linkedin as mod
from core.storage import JobStorage
from tests._linkedin_fakes import REFUSAL, Harness, jid, listing_df, ok_detail, pair, refused_detail

ROOT = pathlib.Path(__file__).resolve().parents[1]
NEW_FIELDS = ("requests", "refusals", "retries", "pause_seconds", "descriptions_capped")


def _empty(term, loc, n):
    return listing_df([])


# ── US4: the report ──────────────────────────────────────────────────────────

def test_run_report_carries_the_new_fields_and_the_summary_line_prints_them(monkeypatch, capsys):
    h = Harness(monkeypatch, _empty)
    h.run()
    assert all(k in h.scraper.run_report for k in NEW_FIELDS)
    out = capsys.readouterr().out
    assert "requests 29" in out and "refusals 0" in out and "retries 0" in out and "pause " in out and "capped 0" in out


def test_source_run_event_carries_the_new_fields():
    report = {"outcome": "completed", "searches": 29, "requests": 93, "refusals": 4, "retries": 4,
              "pause_seconds": 2410.5, "descriptions_capped": 22, "cap_hit": True}
    ev = scrape_mod._source_run_event("linkedin", report)
    assert ev["requests"] == 93 and ev["refusals"] == 4 and ev["retries"] == 4
    assert ev["pause_seconds"] == 2410.5 and ev["descriptions_capped"] == 22
    bare = scrape_mod._source_run_event("linkedin", {"outcome": "completed"})
    assert all(bare[k] == 0 for k in NEW_FIELDS)


def test_source_run_detail_format_is_pinned():
    report = {"searches": 29, "listings": 183, "descriptions": 60, "known_skipped": 96, "failed": 1,
              "requests": 93, "refusals": 4, "retries": 4, "pause_seconds": 2410.5,
              "descriptions_capped": 22, "cap_hit": True, "stopped_at": None, "detail": None}
    assert JobStorage.source_run_detail(report) == (
        "searches=29 listings=183 descriptions=60 known_skipped=96 failed=1 requests=93 refusals=4 "
        "retries=4 pause_seconds=2410.5 descriptions_capped=22 cap_hit")
    report.update(stopped_at=9, detail="listing: blocked")
    assert JobStorage.source_run_detail(report).endswith(
        "descriptions_capped=22 stopped_at=9 cap_hit | listing: blocked")


def test_source_run_event_model_accepts_old_and_new_bodies():
    old = SourceRunEvent(type="source_run", source="linkedin", outcome="completed")
    assert all(getattr(old, k) == 0 for k in NEW_FIELDS)
    new = SourceRunEvent(type="source_run", source="linkedin", outcome="stopped_429", requests=5, refusals=4,
                         retries=3, pause_seconds=275.1, descriptions_capped=2)
    assert (new.requests, new.pause_seconds, new.descriptions_capped) == (5, 275.1, 2)
    # the retired outcome is still accepted by the contract (never emitted any more)
    assert SourceRunEvent(type="source_run", source="linkedin", outcome="skipped_cooldown").outcome == "skipped_cooldown"


def test_orchestrator_never_emits_or_records_skipped_cooldown():
    src = (ROOT / "core" / "scrape.py").read_text()
    assert "cooling_down" not in src and "record_source_run(slug, \"skipped_cooldown\"" not in src
    assert "skipped_cooldown\"}" not in src


# ── E1: the per-request log ──────────────────────────────────────────────────

def test_request_log_records_kind_status_retry_and_pause_before_each_request(monkeypatch):
    first = pair(mod.LINKEDIN_SEARCHES[0])

    def listing(t, c, n):
        if (t, c) == pair(mod.LINKEDIN_SEARCHES[3]) and n == 1:
            return listing_df([], error=REFUSAL)
        return listing_df([1, 2]) if (t, c) == first else listing_df([])

    def detail(job_id, n):
        return refused_detail(job_id, n) if (job_id == jid(1) and n == 1) else ok_detail(job_id, n)
    h = Harness(monkeypatch, listing, detail)
    h.run()
    log = h.scraper.request_log
    assert len(log) == h.scraper.run_report["requests"] == 29 + 1 + 2 + 1
    assert log[0] == {"kind": "listing", "http": 200, "verdict": "ok", "retry": 0, "pause_before": 0.0}
    refused = [r for r in log if r["verdict"] == "refused"]
    assert [(r["kind"], r["http"], r["retry"]) for r in refused] == [("listing", 429, 0), ("description", 429, 0)]
    repeats = [r for r in log if r["retry"] == 1]
    assert len(repeats) == 2 and all(60 <= r["pause_before"] <= 120 for r in repeats)
    descs = [r for r in log if r["kind"] == "description" and r["retry"] == 0 and r["verdict"] == "ok"]
    assert descs and all(15 <= r["pause_before"] <= 30 for r in descs[1:])


# ── C2: the probe is a constructor argument, nothing else ────────────────────

def test_probe_is_off_by_default(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: listing_df(range(1, 21)) if (t, c) == pair(mod.LINKEDIN_SEARCHES[0])
                else listing_df([]), ok_detail)
    h.run()
    assert len(h.listing_calls) == 29 and len(h.detail_calls) == 20


def test_probe_slices_to_three_searches_and_five_descriptions(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: listing_df(range(1, 21)) if (t, c) == pair(mod.LINKEDIN_SEARCHES[0])
                else listing_df([]), ok_detail, probe=True)
    h.run()
    assert len(h.listing_calls) == 3 and len(h.detail_calls) == 5
    rep = h.scraper.run_report
    assert rep["searches"] == 3 and rep["descriptions"] == 5 and rep["descriptions_capped"] == 15


def test_nothing_in_production_code_or_deploy_files_turns_the_probe_on():
    src = (ROOT / "core" / "scrapers" / "boards" / "linkedin.py").read_text()
    assert not re.search(r"os\.environ|getenv", src)                  # no environment read in the scraper
    for rel in ("docker-compose.yml", "scripts/staging.sh", "scripts/deploy.sh", "core/scrape.py", "core/worker.py"):
        text = (ROOT / rel).read_text()
        assert not re.search(r"linkedin_probe|probe\s*=|LINKEDIN_PROBE", text), rel
    runner = (ROOT / "scripts" / "linkedin_probe.py").read_text()
    assert "probe=True" in runner and "--staging" in runner


def test_probe_runner_refuses_without_the_staging_flag(capsys):
    from scripts import linkedin_probe
    assert linkedin_probe.main([]) == 2
    assert "--staging" in capsys.readouterr().err


# ── Purity: no HTTP request to the platform during the LinkedIn waits ────────

def test_the_scraper_makes_no_platform_request_while_it_waits(monkeypatch):
    httpx = pytest.importorskip("httpx")

    def boom(*a, **k):
        raise AssertionError("the scraper must stay pure: no platform HTTP request during a run")
    monkeypatch.setattr(httpx.Client, "send", boom)

    def listing(t, c, n):
        return listing_df([], error=REFUSAL) if (t, c) == pair(mod.LINKEDIN_SEARCHES[3]) and n == 1 else listing_df([])
    h = Harness(monkeypatch, listing)
    h.run()
    assert h.scraper.run_report["outcome"] == "completed"
