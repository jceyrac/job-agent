"""T001 — the transition graph (spec 047, cto B1 + PO decisions)."""
from core.transitions import is_allowed, allowed_next_statuses


def _offered(status):
    return {t.status for t in allowed_next_statuses(status)}


def test_offered_edges_from_new():
    assert _offered("new") == {"queued", "applied", "archived"}


def test_system_edges_hidden_from_ui():
    for status in ("new", "queued", "ready"):
        assert "ready" not in _offered(status)
        assert "expired" not in _offered(status)


def test_system_edges_accepted():
    assert is_allowed("new", "ready")       # cv_agent approve
    assert is_allowed("queued", "ready")
    assert is_allowed("new", "expired")     # tracker Expire
    assert is_allowed("queued", "expired")


def test_same_status_is_noop():
    assert is_allowed("new", "new")
    assert is_allowed("ready", "ready")
    assert is_allowed("archived", "archived")


def test_reopen_and_offer_archived_kept():
    assert is_allowed("rejected", "new")
    assert is_allowed("withdrawn", "new")
    assert is_allowed("expired", "new")
    assert is_allowed("archived", "new")
    assert is_allowed("offer", "archived")


def test_queued_offers_back_to_feed():
    assert "new" in _offered("queued")


def test_ready_offers_queued():
    assert "queued" in _offered("ready")


def test_disallowed_edges():
    assert not is_allowed("rejected", "interviewing")
    assert not is_allowed("new", "rejected")
    assert not is_allowed("applied", "new")


def test_kind_and_flags():
    by_status = {t.status: t for t in allowed_next_statuses("new")}
    assert by_status["queued"].kind == "plain"
    assert by_status["queued"].requires_date is False
    assert by_status["queued"].requires_reason is False
    assert by_status["applied"].kind == "lifecycle"
    assert by_status["applied"].requires_date is True
    assert by_status["archived"].requires_reason is True
