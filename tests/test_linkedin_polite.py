"""Spec 051 — LinkedIn polite scraping: static list, pacing, bounded retry,
unknown-only descriptions, traceback logging. No network, injected clock/RNG."""
from __future__ import annotations

import pandas as pd

from core.scrapers.boards import linkedin as mod
from core.scrapers.boards._linkedin_detail import DetailResult
from tests._linkedin_fakes import (REFUSAL, Harness, jid, listing_df, ok_detail,
                                   refused_detail, url)

COUNTRIES = ["Switzerland", "France", "United Kingdom", "Netherlands", "Germany", "Austria"]
TERMS = ["product manager", "product owner", "head of product", "product lead"]


def _empty(term, loc, n):
    return listing_df([])


# ── US1: the static list ─────────────────────────────────────────────────────

def test_static_list_is_25_distinct_pairs():
    pairs = mod.LINKEDIN_SEARCHES
    assert len(pairs) == 25 == len({(t.lower(), c.lower()) for t, c in pairs})
    assert {t for t, c in pairs if c != "France" or t != "chef de produit"} == set(TERMS)
    assert {c for _, c in pairs} == set(COUNTRIES)
    assert [c for t, c in pairs if t == "chef de produit"] == ["France"]
    for banned in ("Russia", "Türkiye", "Turkiye", "Turkey"):
        assert banned not in {c for _, c in pairs}


def test_run_uses_the_static_list_and_ignores_filter_titles_and_locations(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.scraper._locations = ["Russia", "Türkiye"]
    h.run()
    assert [(c["search_term"], c["location"]) for c in h.listing_calls] == list(mod.LINKEDIN_SEARCHES)


def test_listing_calls_are_listing_only_with_unchanged_sizes(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.run()
    for c in h.listing_calls:
        assert c["hours_old"] == 240
        assert not c.get("fetch_description") and not c.get("linkedin_fetch_description")
        assert c["results_wanted"] == (25 if c["location"] == "Switzerland" else 15)


def test_search_pauses_in_8_20_and_vary(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.run()
    pauses = h.sleeps_before("list")
    assert len(pauses) == 24                     # none before the first search
    assert all(8 <= p <= 20 for p in pauses)
    assert len(set(round(p, 3) for p in pauses)) > 10


def test_detail_pauses_in_2_5(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: listing_df(range(1, 7)) if (t, c) == mod.LINKEDIN_SEARCHES[0] else listing_df([]),
                ok_detail)
    h.run()
    pauses = h.sleeps_before("detail")
    assert len(pauses) == 5 and all(2 <= p <= 5 for p in pauses)


# ── US3: descriptions only for unknown jobs ─────────────────────────────────

def _one_search(ns):
    first = mod.LINKEDIN_SEARCHES[0]
    return lambda t, c, n: listing_df(ns) if (t, c) == first else listing_df([])


def test_description_fetched_only_for_unknown_ids(monkeypatch):
    h = Harness(monkeypatch, _one_search([1, 2, 3, 4]), ok_detail, known_urls=[url(1), url(3)])
    jobs = h.run()
    assert sorted(h.detail_calls) == sorted([jid(2), jid(4)])
    by_id = {j.url.rsplit("/", 1)[1]: j for j in jobs}
    assert set(by_id) == {jid(n) for n in (1, 2, 3, 4)}
    assert by_id[jid(1)].description is None and by_id[jid(1)].description_md is None   # known: untouched
    assert by_id[jid(2)].description_md.startswith("## Responsibilities")
    assert by_id[jid(2)].description and "##" not in by_id[jid(2)].description
    assert h.scraper.run_report["known_skipped"] == 2 and h.scraper.run_report["descriptions"] == 2


def test_known_id_with_another_url_spelling_is_recognised(monkeypatch):
    spelled = f"https://ch.linkedin.com/jobs/view/senior-product-manager-at-acme-{jid(1)}?trk=public"
    h = Harness(monkeypatch, _one_search([1]), ok_detail, known_urls=[spelled.replace("senior-product-manager-at-acme-", "")])
    h.run()
    assert h.detail_calls == []


def test_cap_150_descriptions_rest_left_for_tomorrow(monkeypatch):
    h = Harness(monkeypatch, _one_search(range(1, 201)), ok_detail)
    jobs = h.run()
    assert len(h.detail_calls) == 150
    assert len(jobs) == 150                     # the 50 beyond the cap are not submitted (would stay description-less)
    assert h.scraper.run_report["cap_hit"] is True


def test_failed_description_drops_the_posting(monkeypatch):
    def detail(job_id, n):
        return DetailResult("failed", None, 200) if job_id == jid(2) else ok_detail(job_id, n)
    h = Harness(monkeypatch, _one_search([1, 2, 3]), detail)
    jobs = h.run()
    assert {j.url.rsplit("/", 1)[1] for j in jobs} == {jid(1), jid(3)}
    assert h.scraper.run_report["failed"] == 1


def test_no_known_urls_means_everything_unknown(monkeypatch):
    for known in (None, []):
        h = Harness(monkeypatch, _one_search([1, 2]), ok_detail, known_urls=known)
        assert len(h.run()) == 2 and len(h.detail_calls) == 2


def test_duplicates_across_searches_are_fetched_once(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: listing_df([1, 2]), ok_detail)
    jobs = h.run()
    assert len(jobs) == 2 and len(h.detail_calls) == 2


# ── US2 / O11: bounded retry, then stop ─────────────────────────────────────

def _refuse_on(search_index, times):
    """Listing script: the search at `search_index` is refused for its first `times` calls."""
    target = mod.LINKEDIN_SEARCHES[search_index]

    def listing(t, c, n):
        if (t, c) == target and n <= times:
            return listing_df([], error=REFUSAL)
        return listing_df([])
    return listing


def test_one_refusal_then_success_continues_without_stop(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(3, 1))
    h.run()
    assert h.count("list") == 26                 # 25 searches + 1 repeat
    repeat_pause = [e for i, e in enumerate(h.events) if e[0] == "sleep" and h.events[i + 1][0] == "list"
                    and h.events[i + 1][1:3] == h.events[i - 1][1:3]]
    assert any(20 <= e[1] <= 40 for e in repeat_pause)
    assert h.scraper.run_report["outcome"] == "completed"


def test_second_consecutive_refusal_stops_the_run(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(8, 99))
    h.run()
    assert h.count("list") == 8 + 2              # 8 done, the 9th and its one repeat
    assert h.events[-1][0] == "list"            # nothing after the second refusal
    rep = h.scraper.run_report
    assert rep["outcome"] == "stopped_429" and rep["stopped_at"] == 9


def test_partial_postings_are_kept_on_stop(monkeypatch):
    def listing(t, c, n):
        if (t, c) == mod.LINKEDIN_SEARCHES[0]:
            return listing_df([1, 2])
        return listing_df([], error=REFUSAL)
    h = Harness(monkeypatch, listing, ok_detail, known_urls=[url(1)])
    jobs = h.run()
    assert h.scraper.run_report["outcome"] == "stopped_429"
    assert h.detail_calls == []                  # stopped in the listing phase: no descriptions requested
    # known jobs collected before the stop are kept (their last_seen is refreshed);
    # unknown ones have no description and are left for the next run (O4)
    assert [j.url.rsplit("/", 1)[1] for j in jobs] == [jid(1)]


def test_success_between_refusals_resets_the_state(monkeypatch):
    calls = {}

    def listing(t, c, n):
        calls[(t, c)] = n
        if (t, c) in (mod.LINKEDIN_SEARCHES[2], mod.LINKEDIN_SEARCHES[5]) and n == 1:
            return listing_df([], error=REFUSAL)
        return listing_df([])
    h = Harness(monkeypatch, listing)
    h.run()
    assert h.scraper.run_report["outcome"] == "completed" and h.count("list") == 27


def test_retry_cap_is_three_per_run(monkeypatch):
    refused = {mod.LINKEDIN_SEARCHES[i] for i in (1, 3, 5, 7)}      # 4 searches each refused once

    def listing(t, c, n):
        return listing_df([], error=REFUSAL) if (t, c) in refused and n == 1 else listing_df([])
    h = Harness(monkeypatch, listing)
    h.run()
    assert h.scraper.run_report["outcome"] == "stopped_429"
    assert h.count("list") == 8 + 3              # 3 repeats used; the 4th refusal stops without a repeat
    assert h.scraper.run_report["stopped_at"] == 8


def test_403_and_blocked_page_count_as_refusals(monkeypatch):
    for err in ("response status code 403 (blocked: use a proxy)", "unexpected page with no jobs (blocked?)"):
        h = Harness(monkeypatch, lambda t, c, n, err=err: listing_df([], error=err))
        h.run()
        assert h.scraper.run_report["outcome"] == "stopped_429" and h.count("list") == 2


def test_timeout_is_a_refusal_and_stops_without_repeat(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: None)
    h.run()
    assert h.count("list") == 1 and h.scraper.run_report["outcome"] == "stopped_429"


def test_detail_refusal_retried_once_then_stops(monkeypatch):
    h = Harness(monkeypatch, _one_search([1, 2, 3]), refused_detail)
    jobs = h.run()
    assert h.detail_calls == [jid(1), jid(1)]    # one request and its one repeat, then stop
    assert jobs == [] and h.scraper.run_report["outcome"] == "stopped_429"


def test_detail_refusal_then_success_continues(monkeypatch):
    def detail(job_id, n):
        return refused_detail(job_id, n) if (job_id == jid(2) and n == 1) else ok_detail(job_id, n)
    h = Harness(monkeypatch, _one_search([1, 2, 3]), detail)
    jobs = h.run()
    assert len(jobs) == 3 and h.scraper.run_report["outcome"] == "completed"


def test_detail_stop_keeps_already_described_postings(monkeypatch):
    def detail(job_id, n):
        return ok_detail(job_id, n) if job_id == jid(1) else refused_detail(job_id, n)
    h = Harness(monkeypatch, _one_search([1, 2, 3]), detail)
    jobs = h.run()
    assert [j.url.rsplit("/", 1)[1] for j in jobs] == [jid(1)]


# ── US4: a failure leaves a trace ───────────────────────────────────────────

def test_unexpected_exception_is_traced_and_the_run_continues(monkeypatch, capsys):
    def listing(t, c, n):
        if (t, c) == mod.LINKEDIN_SEARCHES[4]:
            raise TypeError("expected string or bytes-like object, got 'float'")
        return listing_df([])
    h = Harness(monkeypatch, listing)
    h.run()
    out = capsys.readouterr().out
    t, c = mod.LINKEDIN_SEARCHES[4]
    assert t in out and c in out and "TypeError" in out and "Traceback (most recent call last)" in out
    assert h.count("list") == 25 and h.scraper.run_report["outcome"] == "completed"


def test_a_refusal_is_not_logged_as_an_unexpected_error(monkeypatch, capsys):
    h = Harness(monkeypatch, lambda t, c, n: listing_df([], error=REFUSAL))
    h.run()
    assert "Traceback" not in capsys.readouterr().out


# ── M4 (evals T033): postings without a job id are counted, not silently dropped ──

def test_postings_without_a_job_id_are_counted_on_the_run_line(monkeypatch, capsys):
    def listing(t, c, n):
        if (t, c) != mod.LINKEDIN_SEARCHES[0]:
            return listing_df([])
        df = listing_df([1, 2])
        df.loc[len(df)] = df.iloc[0]
        df.loc[len(df) - 1, "job_url"] = "https://www.linkedin.com/jobs/collections/recommended"
        return df
    h = Harness(monkeypatch, listing, ok_detail)
    jobs = h.run()
    assert h.scraper.run_report["no_id"] == 1 and len(jobs) == 2
    assert "no_id 1" in capsys.readouterr().out
