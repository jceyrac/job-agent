"""Regression tests for spec 036b Phase 1 (revision fidelity).

Each test is seeded with the Hivemind / Overstory / Jobgether defect strings and
must fail on the pre-Phase-1 code (T002/T006/T009/T011/T013/T017 — test-first).
"""

import json

from core.cv_agent.notes import (
    cv_blob,
    extract_quoted_spans,
    note_status,
    removed_phrase,
    span_in_cv,
    split_notes,
)
from core.cv_agent.lint import (
    _check_banned_phrases,
    _check_notes_applied,
    _check_spaced_dash,
    _check_unsupported_terms,
    _check_verbatim_from_master,
)
from core.cv_agent.stem import stem
from core.cv_agent.review import diff_cv


def _cv(**over):
    data = {
        "title": "Senior Product Manager",
        "profile": "Hands-on product leader.",
        "competencies": [["Product", "strategy, roadmap"]],
        "roles": [{"title": "PM", "dates": "2020 — Present", "sub": "Acme", "bullets": ["Led the roadmap"]}],
        "education": [["MSc", "Computer Science"]],
        "languages": [["English", "Fluent"]],
        "interests": [["Tech", "AI"]],
    }
    data.update(over)
    return data


# ── US2: note splitting + deterministic verifier ───────────────────────────

def test_split_notes_lines():
    assert split_notes("£ → €\nno spaced dashes\nteams of 5") == [
        "£ → €", "no spaced dashes", "teams of 5",
    ]


def test_split_notes_single_paragraph_sentences():
    assert split_notes("Add what is missing for this role, without inventing anything. Also drop the filler.") == [
        "Add what is missing for this role, without inventing anything.",
        "Also drop the filler.",
    ]


def test_note_status_remove_applied():
    cv = cv_blob(_cv(profile="plain profile"))
    assert note_status('remove "on-chain asset migration"', cv) == "applied"


def test_note_status_remove_open():
    cv = cv_blob(_cv(profile="on-chain asset migration"))
    assert note_status('remove "on-chain asset migration"', cv) == "open"


def test_note_status_replace():
    cv = cv_blob(_cv(profile="€3.5M budget"))
    assert note_status('replace "£" with "€"', cv) == "applied"
    assert note_status('"£" → "€"', cv) == "applied"


def test_note_status_unverified():
    assert note_status("make it more senior", cv_blob(_cv())) == "unverified"


def test_removed_phrase():
    assert removed_phrase('remove "on-chain asset migration"') == "on-chain asset migration"
    assert removed_phrase('replace "£" with "€"') == "£"


# ── US4b: critique quoted-span extraction ──────────────────────────────────

def test_extract_quoted_spans():
    entry = 'invented claim "entity resolution & duplicate-record handling" (competencies) and «Customer Success partnership»'
    assert "entity resolution & duplicate-record handling" in extract_quoted_spans(entry)
    assert "Customer Success partnership" in extract_quoted_spans(entry)


def test_span_in_cv_normalisation():
    cv = cv_blob(_cv(profile="entity resolution and duplicate-record handling"))
    assert span_in_cv("entity resolution & duplicate-record handling", cv)
    assert not span_in_cv("subscription & checkout experiences", cv)


# ── US4/US4c: lint extensions ──────────────────────────────────────────────

def test_spaced_dash_flags():
    res = _check_spaced_dash(_cv(profile="Led 0 to 1 - from MVP"))
    assert res["status"] == "fail"


def test_spaced_dash_allows_dates():
    res = _check_spaced_dash(_cv(roles=[{"title": "PM", "dates": "2020 - 2023", "sub": "Acme", "bullets": ["x"]}]))
    assert res["status"] == "pass"


def test_unsupported_terms_entity_matching():
    master_facts = json.dumps({"profile": "product leader in fintech", "roles": []})
    data = _cv(profile="built entity-matching and subscription checkout solutions")
    res = _check_unsupported_terms(data, master_facts, ["Entity Resolution"], ["subscription & checkout"])
    assert res["status"] == "fail"
    detail = res["detail"].lower()
    assert "entity" in detail
    assert "subscription" in detail


def test_unsupported_terms_stop_words_ignored():
    master_facts = json.dumps({"profile": "product leader", "roles": []})
    data = _cv(profile="Customer Success partnership")
    res = _check_unsupported_terms(data, master_facts, [], ["Customer Success partnership"])
    assert res["status"] == "pass"


def test_notes_applied_open_fails():
    items = [{"text": 'remove "X"', "status": "open", "source": "reject"}]
    assert _check_notes_applied(items)["status"] == "fail"


def test_notes_applied_all_applied_passes():
    items = [{"text": 'remove "X"', "status": "applied", "source": "reject"}]
    assert _check_notes_applied(items)["status"] == "pass"


def test_banned_phrases_thread_union():
    data = _cv(profile="entity resolution experience")
    res = _check_banned_phrases(data, thread_ban_list=["entity resolution"])
    assert res["status"] == "fail"


def test_stemmer_shared_roots():
    # evals round 3: related word forms must share one root (false neg/pos fix).
    assert stem("tokenized") == stem("tokenization")
    assert stem("tokenisation") == stem("tokenization")
    assert stem("tokenize") == stem("tokenise")
    assert stem("stake") == stem("staking")
    assert stem("service") == stem("services")


# ── US9: verbatim_from_master ───────────────────────────────────────────────

def test_verbatim_from_master_fails_on_invented():
    master = {"roles": [{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["real bullet"]}],
              "competencies": [["Product", "roadmap"]], "education": [["MSc", "CS"]]}
    data = _cv(competencies=[["Product", "roadmap"]], education=[["MSc", "CS"]],
               roles=[{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["INVENTED bullet"]}])
    assert _check_verbatim_from_master(data, master)["status"] == "fail"


def test_verbatim_from_master_passes_on_verbatim():
    master = {"roles": [{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["real bullet"]}],
              "competencies": [["Product", "roadmap"]], "education": [["MSc", "CS"]]}
    data = _cv(competencies=[["Product", "roadmap"]], education=[["MSc", "CS"]],
               roles=[{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["real bullet"]}])
    assert _check_verbatim_from_master(data, master)["status"] == "pass"


# ── US1: revision_diff ─────────────────────────────────────────────────────

def test_diff_cv_paths():
    old = _cv(roles=[{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["a", "b"]}])
    new = _cv(roles=[{"title": "PM", "dates": "2020", "sub": "Acme", "bullets": ["a", "CHANGED"]}])
    diffs = diff_cv(old, new)
    assert {"path": "roles[0].bullets[1]", "before": "b", "after": "CHANGED"} in diffs
