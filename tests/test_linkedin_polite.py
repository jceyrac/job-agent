"""Spec 051/057 — LinkedIn polite scraping: static list, one page per call, slow
pacing, retry with long pauses, unknown-only descriptions with a budget, traceback
logging. No network, injected clock/RNG."""
from __future__ import annotations

import pandas as pd

from core.scrapers.boards import linkedin as mod
from core.scrapers.boards._linkedin_detail import DetailResult
from tests._linkedin_fakes import (REFUSAL, Harness, jid, listing_df, ok_detail,
                                   pair, refused_detail, url)

COUNTRIES = ["Switzerland", "France", "United Kingdom", "Netherlands", "Germany", "Austria"]
TERMS = ["product manager", "product owner", "head of product", "product lead"]
SEARCHES = mod.LINKEDIN_SEARCHES


def _empty(term, loc, n):
    return listing_df([])


# ── US2: the static list, one page per call ──────────────────────────────────

def test_static_list_is_29_distinct_calls():
    assert len(SEARCHES) == 29 == len({(t.lower(), c.lower(), o) for t, c, o in SEARCHES})
    assert {t for t, c, o in SEARCHES if (t, c) != ("chef de produit", "France")} == set(TERMS)
    assert {c for _, c, _ in SEARCHES} == set(COUNTRIES)
    assert [c for t, c, _ in SEARCHES if t == "chef de produit"] == ["France"]
    for banned in ("Russia", "Türkiye", "Turkiye", "Turkey"):
        assert banned not in {c for _, c, _ in SEARCHES}


def test_page_two_is_asked_for_only_in_switzerland_right_after_page_one():
    page2 = [(i, t) for i, (t, c, o) in enumerate(SEARCHES) if o == 10]
    assert len(page2) == 4 and all(SEARCHES[i][1] == "Switzerland" for i, _ in page2)
    for i, term in page2:
        assert SEARCHES[i - 1] == (term, "Switzerland", 0)
    assert all(o == 0 for _, c, o in SEARCHES if c != "Switzerland")


def test_run_uses_the_static_list_and_ignores_filter_titles_and_locations(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.scraper._locations = ["Russia", "Türkiye"]
    h.run()
    assert [(c["search_term"], c["location"], c["offset"]) for c in h.listing_calls] == list(SEARCHES)


def test_every_call_is_one_listing_page_of_ten(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.run()
    assert len(h.listing_calls) == 29
    for c in h.listing_calls:
        assert c["hours_old"] == 240 and c["results_wanted"] == 10 == mod.RESULTS_PER_CALL
        assert not c.get("fetch_description") and not c.get("linkedin_fetch_description")


def test_search_pauses_in_35_55_and_vary(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.run()
    pauses = h.sleeps_before("list")
    assert len(pauses) == 28                     # none before the first search
    assert all(35 <= p <= 55 for p in pauses)
    assert len(set(round(p, 3) for p in pauses)) > 10


def test_detail_pauses_in_15_30_and_none_before_the_first(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: listing_df(range(1, 7)) if (t, c) == pair(SEARCHES[0]) else listing_df([]),
                ok_detail)
    h.run()
    pauses = h.sleeps_before("detail")
    assert len(pauses) == 5 and all(15 <= p <= 30 for p in pauses)
    first_detail = next(i for i, e in enumerate(h.events) if e[0] == "detail")
    assert h.events[first_detail - 1][0] == "list"          # no pause before the first description


def test_pause_seconds_is_the_sum_of_every_sleep_retry_pauses_included(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(3, 1))
    h.run()
    total = sum(e[1] for e in h.events if e[0] == "sleep")
    assert h.scraper.run_report["pause_seconds"] == round(total, 1)


# ── US3: descriptions only for unknown jobs, budget 60 ──────────────────────

def _one_search(ns):
    first = pair(SEARCHES[0])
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


def test_budget_60_descriptions_in_listing_order_rest_left_for_tomorrow(monkeypatch):
    h = Harness(monkeypatch, _one_search(range(1, 101)), ok_detail)
    jobs = h.run()
    assert mod.MAX_DESCRIPTIONS_PER_RUN == 60
    assert h.detail_calls == [jid(n) for n in range(1, 61)]         # listing order, no title ordering
    assert len(jobs) == 60                      # the 40 beyond the budget are not submitted (would stay description-less)
    rep = h.scraper.run_report
    assert rep["cap_hit"] is True and rep["descriptions_capped"] == 40


def test_under_budget_means_no_cap(monkeypatch):
    h = Harness(monkeypatch, _one_search(range(1, 11)), ok_detail)
    h.run()
    rep = h.scraper.run_report
    assert rep["cap_hit"] is False and rep["descriptions_capped"] == 0


def test_wall_clock_guard_stops_new_fetches_and_counts_the_rest(monkeypatch):
    box = {}

    def detail(job_id, n):
        box["h"].now += 1500                    # each description "takes" 25 minutes of the fake clock
        return ok_detail(job_id, n)
    h = box["h"] = Harness(monkeypatch, _one_search(range(1, 11)), detail)
    jobs = h.run()
    assert mod.LINKEDIN_BUDGET_SECONDS == 3300
    assert len(h.detail_calls) == 2 and len(jobs) == 2
    rep = h.scraper.run_report
    assert rep["outcome"] == "completed" and rep["descriptions_capped"] == 8 and rep["cap_hit"] is True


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


# ── US1: a refusal pauses the run, it does not end it ───────────────────────

def _refuse_on(search_index, times):
    """Listing script: the call at `search_index` is refused for its first `times` calls."""
    target = pair(SEARCHES[search_index])

    def listing(t, c, n):
        if (t, c) == target and n <= times:
            return listing_df([], error=REFUSAL)
        return listing_df([])
    return listing


def _refuse_many(first_times: dict):
    """`{search_index: times}`: each call refused for its first `times` calls."""
    targets = {pair(SEARCHES[i]): t for i, t in first_times.items()}

    def listing(t, c, n):
        return listing_df([], error=REFUSAL) if n <= targets.get((t, c), 0) else listing_df([])
    return listing


def _retry_pauses(h):
    """Sleeps that sit between two identical consecutive requests (a repeat)."""
    out = []
    for i, e in enumerate(h.events):
        if e[0] == "sleep" and 0 < i < len(h.events) - 1 and h.events[i - 1] == h.events[i + 1] \
                and h.events[i - 1][0] in ("list", "detail"):
            out.append(e[1])
    return out


def test_refusal_then_success_on_a_search_continues_without_stop(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(3, 1))
    h.run()
    rep = h.scraper.run_report
    assert h.count("list") == 30                 # 29 searches + 1 repeat
    assert rep["outcome"] == "completed"
    assert (rep["requests"], rep["refusals"], rep["retries"]) == (30, 1, 1)
    pauses = _retry_pauses(h)
    assert len(pauses) == 1 and 60 <= pauses[0] <= 120


def test_refusal_then_success_on_a_search_and_on_a_description(monkeypatch):
    def detail(job_id, n):
        return refused_detail(job_id, n) if (job_id == jid(2) and n == 1) else ok_detail(job_id, n)
    first = pair(SEARCHES[0])

    def listing(t, c, n):
        if (t, c) == pair(SEARCHES[3]) and n == 1:
            return listing_df([], error=REFUSAL)
        return listing_df([1, 2, 3]) if (t, c) == first else listing_df([])
    h = Harness(monkeypatch, listing, detail)
    jobs = h.run()
    rep = h.scraper.run_report
    assert len(jobs) == 3 and rep["outcome"] == "completed"
    assert (rep["refusals"], rep["retries"]) == (2, 2)
    assert len(_retry_pauses(h)) == 2 and all(60 <= p <= 120 for p in _retry_pauses(h))
    assert h.detail_calls.count(jid(2)) == 2


def test_three_repeats_then_success_is_still_a_normal_run(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(4, 3))
    h.run()
    rep = h.scraper.run_report
    assert rep["outcome"] == "completed" and h.count("list") == 29 + 3
    assert (rep["refusals"], rep["retries"]) == (3, 3)


def test_the_fourth_refusal_of_one_request_stops_the_run(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(9, 99))
    h.run()
    rep = h.scraper.run_report
    assert h.count("list") == 9 + 4              # 9 done, then the 10th and its 3 repeats
    assert h.events[-1][0] == "list"            # nothing after the last refusal
    assert rep["outcome"] == "stopped_429" and rep["stopped_at"] == 10
    assert (rep["refusals"], rep["retries"]) == (4, 3)


def test_the_repeat_sends_the_identical_call_arguments(monkeypatch):
    h = Harness(monkeypatch, _refuse_on(5, 2))
    h.run()
    same = [c for c in h.listing_calls if (c["search_term"], c["location"]) == pair(SEARCHES[5])]
    assert len(same) == 3 and same[0] == same[1] == same[2]


def test_the_eighth_refusal_of_the_run_stops_on_a_different_request(monkeypatch):
    h = Harness(monkeypatch, _refuse_many({i: 1 for i in range(2, 10)}))     # 8 searches, each refused once
    h.run()
    rep = h.scraper.run_report
    assert rep["outcome"] == "stopped_429" and rep["stopped_at"] == 10
    assert rep["refusals"] == 8 and rep["retries"] == 7
    assert h.count("list") == 2 + 7 * 2 + 1      # the 8th refusal ends the run with no repeat


def test_the_eighth_refusal_can_arrive_on_a_repeat(monkeypatch):
    h = Harness(monkeypatch, _refuse_many({**{i: 1 for i in (2, 3, 4, 5, 6, 10)}, 11: 99}))
    h.run()
    rep = h.scraper.run_report
    assert rep["outcome"] == "stopped_429" and rep["stopped_at"] == 12
    assert rep["refusals"] == 8 and rep["retries"] == 7
    assert h.count("list") == 11 + 6 + 2         # search 12: first call (7th refusal) and one repeat (8th)
    assert h.events[-1][0] == "list"


def test_partial_postings_are_kept_on_stop(monkeypatch):
    def listing(t, c, n):
        if (t, c) == pair(SEARCHES[0]):
            return listing_df([1, 2])
        return listing_df([], error=REFUSAL)
    h = Harness(monkeypatch, listing, ok_detail, known_urls=[url(1)])
    jobs = h.run()
    assert h.scraper.run_report["outcome"] == "stopped_429"
    assert h.detail_calls == []                  # stopped in the listing phase: no descriptions requested
    # known jobs collected before the stop are kept (their last_seen is refreshed);
    # unknown ones have no description and are left for the next run (O4)
    assert [j.url.rsplit("/", 1)[1] for j in jobs] == [jid(1)]


def test_a_partial_listing_that_is_refused_then_succeeds_adds_each_posting_once(monkeypatch):
    target = pair(SEARCHES[0])

    def listing(t, c, n):
        if (t, c) != target:
            return listing_df([])
        return listing_df([1, 2], error=REFUSAL) if n == 1 else listing_df([1, 2, 3])
    h = Harness(monkeypatch, listing, ok_detail)
    jobs = h.run()
    assert sorted(j.url.rsplit("/", 1)[1] for j in jobs) == sorted(jid(n) for n in (1, 2, 3))
    assert h.scraper.run_report["listings"] == 3 and sorted(h.detail_calls) == sorted(jid(n) for n in (1, 2, 3))


def test_the_last_partial_listing_is_kept_when_the_run_stops_on_it(monkeypatch):
    target = pair(SEARCHES[0])

    def listing(t, c, n):
        return listing_df([1, 2], error=REFUSAL) if (t, c) == target else listing_df([])
    h = Harness(monkeypatch, listing, ok_detail, known_urls=[url(1), url(2)])
    jobs = h.run()
    assert h.scraper.run_report["outcome"] == "stopped_429" and h.scraper.run_report["listings"] == 2
    assert sorted(j.url.rsplit("/", 1)[1] for j in jobs) == [jid(1), jid(2)]


def test_success_between_refusals_does_not_stop(monkeypatch):
    h = Harness(monkeypatch, _refuse_many({2: 1, 5: 1}))
    h.run()
    rep = h.scraper.run_report
    assert rep["outcome"] == "completed" and h.count("list") == 31 and rep["refusals"] == 2


def test_403_and_blocked_page_count_as_refusals(monkeypatch):
    for err in ("response status code 403 (blocked: use a proxy)", "unexpected page with no jobs (blocked?)"):
        h = Harness(monkeypatch, lambda t, c, n, err=err: listing_df([], error=err))
        h.run()
        assert h.scraper.run_report["outcome"] == "stopped_429" and h.count("list") == 4


def test_timeout_stops_at_once_without_repeat(monkeypatch):
    h = Harness(monkeypatch, lambda t, c, n: None)
    h.run()
    rep = h.scraper.run_report
    assert h.count("list") == 1 and rep["outcome"] == "stopped_429"
    assert (rep["refusals"], rep["retries"]) == (0, 0)


def test_detail_refusal_is_repeated_three_times_then_stops(monkeypatch):
    h = Harness(monkeypatch, _one_search([1, 2, 3]), refused_detail)
    jobs = h.run()
    assert h.detail_calls == [jid(1)] * 4        # one request and its three repeats, then stop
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


def test_a_clean_run_counts_its_requests(monkeypatch):
    h = Harness(monkeypatch, _empty)
    h.run()
    rep = h.scraper.run_report
    assert (rep["requests"], rep["refusals"], rep["retries"]) == (29, 0, 0)
    assert rep["descriptions_capped"] == 0 and rep["pause_seconds"] > 0


# ── US4: a failure leaves a trace ───────────────────────────────────────────

def test_unexpected_exception_is_traced_and_the_run_continues(monkeypatch, capsys):
    def listing(t, c, n):
        if (t, c) == pair(SEARCHES[4]):
            raise TypeError("expected string or bytes-like object, got 'float'")
        return listing_df([])
    h = Harness(monkeypatch, listing)
    h.run()
    out = capsys.readouterr().out
    t, c = pair(SEARCHES[4])
    assert t in out and c in out and "TypeError" in out and "Traceback (most recent call last)" in out
    assert h.count("list") == 29 and h.scraper.run_report["outcome"] == "completed"


def test_a_refusal_is_not_logged_as_an_unexpected_error(monkeypatch, capsys):
    h = Harness(monkeypatch, lambda t, c, n: listing_df([], error=REFUSAL))
    h.run()
    assert "Traceback" not in capsys.readouterr().out


# ── M4 (evals T033): postings without a job id are counted, not silently dropped ──

def test_postings_without_a_job_id_are_counted_on_the_run_line(monkeypatch, capsys):
    def listing(t, c, n):
        if (t, c) != pair(SEARCHES[0]):
            return listing_df([])
        df = listing_df([1, 2])
        df.loc[len(df)] = df.iloc[0]
        df.loc[len(df) - 1, "job_url"] = "https://www.linkedin.com/jobs/collections/recommended"
        return df
    h = Harness(monkeypatch, listing, ok_detail)
    jobs = h.run()
    assert h.scraper.run_report["no_id"] == 1 and len(jobs) == 2
    assert "no_id 1" in capsys.readouterr().out
