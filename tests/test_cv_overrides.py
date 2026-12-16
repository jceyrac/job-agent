"""Revision notes become explicit selection overrides (spec 054 addition, CTO R1-R6).

Synthetic master only. The LLM is a stub: it may only classify a line into the closed op list
with target words taken from the line; it never writes CV text and never picks items.
"""
import copy
import json
import os

from core.cv_agent import overrides as ov
from core.cv_agent.select import select_cv

GOLD = json.load(open(os.path.join(os.path.dirname(__file__), "fixtures", "select_golden.json")))
MASTER, REQ = GOLD["master"], GOLD["req"]


def current():
    cv, _ = select_cv(MASTER, REQ, None)
    return cv


# ── R1: parity without overrides ─────────────────────────────────────────────

def test_without_overrides_selection_is_byte_identical_to_the_pre_change_golden():
    for kw in ({}, {"overrides": None}, {"overrides": {}}):
        cv, sel = select_cv(MASTER, REQ, None, **kw)
        assert json.dumps(cv, sort_keys=True, ensure_ascii=False) == json.dumps(GOLD["cv"], sort_keys=True, ensure_ascii=False)
        assert json.dumps(sel, sort_keys=True, ensure_ascii=False) == json.dumps(GOLD["selection"], sort_keys=True, ensure_ascii=False)


# ── rules: English and French ────────────────────────────────────────────────

def test_rules_parse_the_verbs_in_english_and_french():
    p = ov.parse_line
    assert p("Delete the old pm experience")["op"] == "exclude"
    assert p("supprime l'expérience Beta")["op"] == "exclude"
    assert p("Add the side project")["op"] == "include"
    assert p("ajoute le side project")["op"] == "include"
    assert p("Move Payments first")["op"] == "move"
    assert p("Shorten the profile to one line")["op"] == "shorten_profile"
    assert p("raccourcis le profil à 3 lignes")["op"] == "shorten_profile"
    assert p("Shorten the title")["op"] == "shorten_title"
    assert p("make it sound more confident") is None
    assert p('Rewrite the profile without "kubernetes"') == {"op": "other", "target": ""}   # text note: no classifier call


def test_the_target_words_drop_the_noise():
    assert ov.parse_line("Delete the business of fashion experience")["target"] == "business fashion"


def test_shorten_limits_are_explicit_characters():
    assert ov.parse_line("Shorten the profile to one line")["lines"] == 1
    assert ov.parse_line("Shorten the profile description to approximately 3 lines")["lines"] == 3
    assert ov.length_limit({"lines": 1}, 767) == ov.LINE_CHARS
    assert ov.length_limit({"lines": 3}, 767) == 3 * ov.LINE_CHARS
    assert ov.length_limit({"lines": None}, 767) == int(767 * 0.6)
    assert ov.length_limit({"lines": None}, 100) == ov.LINE_CHARS      # never below one line


# ── resolution: unique, ambiguous, none ──────────────────────────────────────

def test_a_role_is_resolved_by_company_words_and_excluded():
    r = ov.apply_line("Delete the Beta experience", MASTER, current(), {})
    assert r["status"] == "applied"
    assert r["overrides"]["exclude_roles"] == ["Old PM||2020 – 2022"]


def test_ambiguous_and_missing_targets_are_reported_never_guessed():
    amb = ov.apply_line("Delete the PM experience", MASTER, current(), {})
    assert amb["status"] == "ambiguous" and len(amb["candidates"]) >= 2
    assert amb["overrides"] == {}
    none = ov.apply_line("Delete the Zeppelin experience", MASTER, current(), {})
    assert none["status"] == "not_found" and none["overrides"] == {}


def test_the_current_role_cannot_be_removed():
    r = ov.apply_line("Delete the Acme experience", MASTER, current(), {})
    assert r["status"] == "not_applied" and "current role" in r["reason"]


def test_a_bullet_and_a_competency_are_excluded_by_their_words():
    cur = current()
    b = ov.apply_line("Remove the bullet about shipped payments API", MASTER, cur, {})
    assert b["status"] == "applied" and b["overrides"]["exclude_bullets"] == ["shipped payments API"]
    c = ov.apply_line("Remove the Analytics competency", MASTER, cur, {})
    assert c["status"] == "applied" and c["overrides"]["exclude_competencies"] == ["Analytics"]


def test_include_only_picks_items_that_exist_in_the_master():
    r = ov.apply_line("Add the side project", MASTER, current(), {})
    assert r["status"] in ("applied", "not_applied")           # already selected scores > 0 in the golden
    r2 = ov.apply_line("Add the Zeppelin role", MASTER, current(), {})
    assert r2["status"] == "not_found" and r2["overrides"] == {}
    inc = ov.apply_line("Add the Oldest PM bullet d1 back", MASTER, {"roles": [{"title": "Oldest PM", "dates": "2016 – 2017", "bullets": ["d2"]}], "competencies": [], "education": []}, {})
    assert inc["status"] == "applied" and inc["overrides"]["include_bullets"] == [["Oldest PM", "d1"]]


def test_include_undoes_an_earlier_exclusion():
    first = ov.apply_line("Delete the Beta experience", MASTER, current(), {})
    cv, _ = select_cv(MASTER, REQ, None, overrides=first["overrides"])
    assert not any(r["title"] == "Old PM" for r in cv["roles"])
    back = ov.apply_line("Add the Beta experience", MASTER, cv, first["overrides"])
    assert back["status"] == "applied" and back["overrides"].get("exclude_roles", []) == []


def test_moving_a_role_never_puts_it_above_the_current_role():
    r = ov.apply_line("Move Older PM first", MASTER, current(), {})
    assert r["status"] == "applied"
    cv, _ = select_cv(MASTER, REQ, None, overrides=r["overrides"])
    titles = [x["title"] for x in cv["roles"]]
    assert titles[0] in ("Current PM", "Side Project") and titles.index("Older PM") < titles.index("Old PM")
    bad = ov.apply_line("Move Older PM above Current PM", MASTER, current(), {})
    assert bad["status"] == "not_applied" and "current role" in bad["reason"]


def test_competencies_can_be_reordered_freely():
    r = ov.apply_line("Move Delivery first", MASTER, current(), {})
    assert r["status"] == "applied"
    cv, _ = select_cv(MASTER, REQ, None, overrides=r["overrides"])
    assert cv["competencies"][0][0] == "Delivery"


# ── selection applies overrides verbatim and only from the master ────────────

def test_overrides_never_add_text_that_is_not_in_the_master():
    cv, _ = select_cv(MASTER, REQ, None, overrides={"include_bullets": [["Old PM", "invented bullet"]],
                                                    "include_roles": ["Nonexistent||2020"],
                                                    "include_competencies": ["Invented"]})
    blob = json.dumps(cv, ensure_ascii=False)
    assert "invented bullet" not in blob and "Nonexistent" not in blob and "Invented" not in blob


def test_overrides_do_not_mutate_the_master_or_the_input():
    m = copy.deepcopy(MASTER)
    ovr = {"exclude_roles": ["Old PM||2020 – 2022"]}
    snap = copy.deepcopy(ovr)
    select_cv(m, REQ, None, overrides=ovr)
    assert m == MASTER and ovr == snap


# ── R2: the LLM fallback is closed ───────────────────────────────────────────

def test_the_llm_fallback_accepts_only_the_closed_vocabulary_and_words_from_the_line():
    def good(lines):
        return [{"op": "exclude", "target": "beta"}]
    assert ov.classify_with_llm(["get Beta out of there"], good) == [{"op": "exclude", "target": "beta"}]
    assert ov.classify_with_llm(["get Beta out"], lambda l: [{"op": "rewrite_everything", "target": "beta"}]) == [None]
    assert ov.classify_with_llm(["get Beta out"], lambda l: [{"op": "exclude", "target": "gamma delta"}]) == [None]   # words not in the line
    assert ov.classify_with_llm(["get Beta out"], lambda l: "not json") == [None]
    assert ov.classify_with_llm(["get Beta out"], lambda l: [{"op": "other", "target": ""}]) == [None]


# ── R4: explicit limits, one retry, honest status ────────────────────────────

def test_a_length_check_names_the_overshoot():
    assert ov.within_limit("x" * 100, 100) is True
    assert ov.within_limit("x" * 101, 100) is False


# ── R5: no em dash ever reaches the render from LLM-written text ─────────────

def test_scrub_dashes_removes_every_em_dash():
    assert "—" not in ov.scrub_text("Led payments — and APIs—fast", sep=", ")
    assert ov.scrub_text("Led payments — and APIs", sep=", ") == "Led payments, and APIs"
    assert ov.scrub_text("Senior PM — Payments", sep=" | ") == "Senior PM | Payments"
    assert ov.scrub_text("2020 – 2022", sep=", ") == "2020 – 2022"      # en dash untouched


def test_a_rewrite_without_note_is_checked_deterministically_against_the_rendered_cv():
    from core.cv_agent.notes import note_status
    assert note_status('Rewrite the profile without "kubernetes"', "led apis at scale") == "applied"
    assert note_status('Rewrite the profile without "kubernetes"', "led kubernetes at scale") == "open"
