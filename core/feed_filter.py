"""core/feed_filter.py — the server-side Feed filter (spec 047, FR-017–FR-022).

Works on the rows `JobStorage.get_all_for_tracker` already returns (fields are
coalesced to ``"unknown"``/``"other"`` there). OR within a facet, AND across.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

UNKNOWN = "unknown"

# Facet name -> the row key it filters on.
_FACET_FIELDS = {
    "work_mode": "work_mode",
    "geo_zone": "geo_zone",
    "country": "company_country",
    "company_size": "company_size",
    "sector": "industry_sector",
    "language": "language_required",
    "contract_type": "contract_type",
    "source": "source",
}


@dataclass
class FeedFilter:
    statuses: list[str] = field(default_factory=list)
    min_score: int | None = None
    posted_within: int | None = None          # 7 | 14 | 30 | None (any)
    work_mode: list[str] = field(default_factory=list)
    geo_zone: list[str] = field(default_factory=list)
    country: list[str] = field(default_factory=list)
    company_size: list[str] = field(default_factory=list)
    sector: list[str] = field(default_factory=list)
    language: list[str] = field(default_factory=list)
    contract_type: list[str] = field(default_factory=list)
    source: list[str] = field(default_factory=list)
    monitored_only: bool = False


def _is_unknown(value) -> bool:
    return value is None or value == "" or value == UNKNOWN


def _matches_multi(value, allowed: list[str]) -> bool:
    if not allowed:
        return True
    if UNKNOWN in allowed and _is_unknown(value):
        return True
    return value in allowed


def _parse_date(value) -> datetime | None:
    """Parse `posted_date` defensively; return a tz-aware datetime or None (S6)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(s[:19], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    # ISO-ish fallback (truncated to date).
    try:
        return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _days_since(value) -> int | None:
    dt = _parse_date(value)
    if dt is None:
        return None
    now = datetime.now(timezone.utc)
    return (now - dt).days


def _matches(row: dict, flt: FeedFilter) -> bool:
    if flt.statuses and row.get("status") not in flt.statuses:
        return False
    if flt.min_score is not None:
        score = row.get("score")
        if score is None or score < flt.min_score:
            return False
    if flt.posted_within is not None:
        # posted_date first, fall back to first_seen (S6).
        days = _days_since(row.get("posted_date") or row.get("first_seen"))
        if days is None or days > flt.posted_within:
            return False
    if flt.monitored_only and not row.get("monitored_company_id"):
        return False
    for facet, field_name in _FACET_FIELDS.items():
        allowed = getattr(flt, facet)
        if not _matches_multi(row.get(field_name), allowed):
            return False
    return True


def apply(rows: list[dict], flt: FeedFilter) -> list[dict]:
    return [r for r in rows if _matches(r, flt)]


def facet_counts(rows: list[dict], flt: FeedFilter) -> dict[str, list[dict]]:
    """Distinct values per facet with counts (including "Unknown"), standard
    counts — each facet counted with the *other* active filters applied (S2)."""
    result: dict[str, list[dict]] = {}
    for facet, field_name in _FACET_FIELDS.items():
        # Neutralise this facet so the count reflects the other filters.
        sub = FeedFilter(**{**flt.__dict__, facet: []})
        seen: dict[str, int] = {}
        unknown_count = 0
        for r in rows:
            if not _matches(r, sub):
                continue
            value = r.get(field_name)
            if _is_unknown(value):
                unknown_count += 1
            else:
                seen[value] = seen.get(value, 0) + 1
        values = [{"value": v, "count": c} for v, c in sorted(seen.items())]
        if unknown_count:
            values.append({"value": UNKNOWN, "count": unknown_count})
        result[facet] = values
    return result
