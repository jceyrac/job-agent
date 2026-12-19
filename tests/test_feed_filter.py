"""T004 — the Feed filter (FR-018/019/020, Principle IX, S6)."""
from datetime import datetime, timedelta, timezone
from core.feed_filter import FeedFilter, apply, facet_counts


def _row(**kw):
    base = dict(status="new", score=8, work_mode="remote", geo_zone="europe",
                company_country="ch", company_size="startup",
                industry_sector="fintech", language_required="english",
                contract_type="permanent", source="board",
                posted_date="2026-12-01", first_seen="2026-12-01",
                monitored_company_id=None)
    base.update(kw)
    return base


def test_or_within_a_facet():
    rows = [_row(work_mode="remote"), _row(work_mode="hybrid"), _row(work_mode="on-site")]
    out = apply(rows, FeedFilter(work_mode=["remote", "hybrid"]))
    assert {r["work_mode"] for r in out} == {"remote", "hybrid"}


def test_and_across_facets():
    rows = [_row(work_mode="remote", geo_zone="europe"),
            _row(work_mode="remote", geo_zone="russia_cis"),
            _row(work_mode="hybrid", geo_zone="europe")]
    out = apply(rows, FeedFilter(work_mode=["remote"], geo_zone=["europe"]))
    assert len(out) == 1 and out[0]["geo_zone"] == "europe"


def test_unknown_selects_null_empty_unknown():
    rows = [_row(work_mode=None), _row(work_mode=""), _row(work_mode="unknown"),
            _row(work_mode="remote")]
    out = apply(rows, FeedFilter(work_mode=["unknown"]))
    assert len(out) == 3


def test_unset_facet_keeps_unknowns():
    rows = [_row(work_mode=None), _row(work_mode="remote")]
    out = apply(rows, FeedFilter())
    assert len(out) == 2  # unknown not silently dropped


def test_status_and_min_score():
    rows = [_row(status="new", score=8), _row(status="queued", score=7),
            _row(status="new", score=4)]
    out = apply(rows, FeedFilter(statuses=["new"], min_score=5))
    assert len(out) == 1 and out[0]["score"] == 8


def test_posted_within_falls_back_to_first_seen():
    # relative dates: a fixed date goes stale as the calendar moves (failed on 2026-12-16)
    recent = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%d")
    rows = [_row(posted_date=recent, first_seen=recent),
            _row(posted_date=None, first_seen="2020-01-01")]  # unparseable → first_seen old
    out = apply(rows, FeedFilter(posted_within=14))
    assert len(out) == 1 and out[0]["posted_date"] == recent


def test_monitored_only():
    rows = [_row(monitored_company_id=5), _row(monitored_company_id=None)]
    out = apply(rows, FeedFilter(monitored_only=True))
    assert len(out) == 1 and out[0]["monitored_company_id"] == 5


def test_facet_counts_include_unknown_and_standard_counts():
    rows = [_row(work_mode="remote", source="board"),
            _row(work_mode=None, source="linkedin"),
            _row(work_mode="remote", source="board")]
    counts = facet_counts(rows, FeedFilter())
    wm = {v["value"]: v["count"] for v in counts["work_mode"]}
    assert wm == {"remote": 2, "unknown": 1}
    src = {v["value"]: v["count"] for v in counts["source"]}
    assert src == {"board": 2, "linkedin": 1}


def test_facet_counts_scoped_to_other_filters():
    rows = [_row(work_mode="remote", geo_zone="europe"),
            _row(work_mode="hybrid", geo_zone="europe")]
    counts = facet_counts(rows, FeedFilter(work_mode=["remote"]))
    gz = {v["value"]: v["count"] for v in counts["geo_zone"]}
    assert gz == {"europe": 1}  # only the remote row, not the hybrid one


def test_facet_counts_scoped_to_status_and_sum_within_feed():
    # X2: counts must not include applied/archived jobs, and every facet's
    # counts sum to at most the Feed total (the status-scoped count).
    rows = [
        _row(status="new", work_mode="remote"),
        _row(status="new", work_mode="hybrid"),
        _row(status="new", work_mode=None),
        _row(status="applied", work_mode="remote"),
        _row(status="archived", work_mode="on-site"),
    ]
    flt = FeedFilter(statuses=["new"])
    total = len(apply(rows, flt))
    assert total == 3
    counts = facet_counts(rows, flt)
    assert set(counts)  # every facet present
    for facet, values in counts.items():
        s = sum(v["count"] for v in values)
        assert s <= total, f"{facet} sums to {s}, exceeds feed total {total}"
