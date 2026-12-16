"""One card per lint/fact finding (spec 054 addition): the exact term, its field, a highlighted context,
a prefilled "Remove it" note and a "Keep it" hint. Pure, synthetic text only."""
from core import cv_findings as F

CV = {
    "title": "Senior Product Manager | Payments",
    "profile": "Led payments APIs with Kubernetes at scale. Grew revenue by 47% for three years.",
    "roles": [{"title": "Lead PM", "dates": "2020 – Present", "sub": "Acme, Zurich",
               "bullets": ["Shipped the payments API", "Mentored 12 engineers"]}],
    "competencies": [["Payments", "PSD2, open banking"], ["Delivery", "agile, Kanban"]],
}


def lint(*items):
    return [{"id": i, "status": "fail", "detail": d} for i, d in items]


def review(*items, critique=False):
    return {"cv": CV, "lint": lint(*items), "critique_unresolved": critique}


def one(rev):
    out = F.build_findings(rev)
    assert len(out) == 1, out
    return out[0]


def test_an_unsupported_term_names_the_term_the_field_and_highlights_it():
    f = one(review(("unsupported_terms", "kubernetes")))
    assert f["check"] == "unsupported_terms" and f["term"] == "kubernetes" and f["field"] == "profile"
    assert f["context"][f["start"]:f["end"]].lower() == "kubernetes"
    assert f["remove_note"] == 'Rewrite the profile without "kubernetes"'
    assert "master CV" in f["hint"]
    assert f["id"] == "unsupported_terms:kubernetes"


def test_every_term_gets_its_own_card():
    out = F.build_findings(review(("unsupported_terms", "kubernetes, payments")))
    assert [f["term"] for f in out] == ["kubernetes", "payments"]
    assert len({f["id"] for f in out}) == 2


def test_a_term_in_the_title_is_located_in_the_title():
    f = one(review(("unsupported_terms", "senior")))
    assert f["field"] == "title" and f["remove_note"] == 'Rewrite the title without "senior"'


def test_a_term_in_a_competency_or_a_bullet_is_removed_by_name():
    f = one(review(("unsupported_terms", "kanban")))
    assert f["field"] == "competency" and f["remove_note"] == 'Remove "Kanban"'
    g = one(review(("unsupported_terms", "mentored")))
    assert g["field"] == "bullet" and g["remove_note"] == 'Remove "Mentored"'


def test_a_number_not_in_the_master_is_a_finding_in_its_field():
    f = one(review(("facts_numbers", "47")))
    assert f["check"] == "facts_numbers" and f["field"] == "profile" and f["term"] == "47"
    assert f["context"][f["start"]:f["end"]] == "47" and "master CV" in f["hint"]


def test_an_em_dash_and_a_spaced_dash_are_findings_with_a_rewrite_note():
    e = one(review(("em_dash", "Led APIs — and teams")))
    assert e["check"] == "em_dash" and e["term"] == "—" and e["remove_note"].startswith("Rewrite the")
    s = one(review(("spaced_dash", "Led APIs - and teams")))
    assert s["check"] == "spaced_dash" and s["remove_note"].startswith("Rewrite the")


def test_a_banned_phrase_is_a_finding():
    f = one(review(("banned_phrases", "grew revenue")))
    assert f["check"] == "banned_phrases" and f["term"] == "grew revenue" and f["field"] == "profile"


def test_length_has_no_term_and_offers_to_shorten():
    f = one(review(("pages", "3 pages")))
    assert f["check"] == "pages" and f["term"] == "3 pages" and f["field"] is None
    assert f["remove_note"] == "Shorten the profile to 3 lines"
    assert "two pages" in f["title"]


def test_rule_findings_without_a_term_or_field_have_no_remove_but_can_be_kept():
    for cid, detail in (("interests_present", "interests section missing"), ("current_role_first", "x"),
                        ("roles_match_master", "Lead PM: dates differ"), ("contact_consistency", "phone"),
                        ("in_progress_courses", "Course X"), ("verbatim_from_master", "a line")):
        f = one(review((cid, detail)))
        assert f["check"] == cid and f["remove_note"] is None and f["title"], cid


def test_the_agents_own_doubts_are_a_finding_too():
    f = one(review(critique=True))
    assert f["check"] == "critique" and f["remove_note"] is None and f["id"] == "critique"


def test_notes_applied_is_not_a_card_it_is_shown_in_notes():
    assert F.build_findings(review(("notes_applied", "some note"))) == []


def test_passing_checks_make_no_cards():
    rev = {"cv": CV, "lint": [{"id": "em_dash", "status": "pass", "detail": ""}], "critique_unresolved": False}
    assert F.build_findings(rev) == []


def test_ids_are_stable_so_a_kept_finding_stays_cleared_after_a_rebuild():
    a = F.build_findings(review(("unsupported_terms", "kubernetes")))[0]["id"]
    b = F.build_findings(review(("unsupported_terms", "kubernetes")))[0]["id"]
    assert a == b


def test_building_findings_logs_nothing(caplog):
    import logging
    with caplog.at_level(logging.DEBUG):
        F.build_findings(review(("unsupported_terms", "kubernetes")))
    assert caplog.records == []
