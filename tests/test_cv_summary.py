"""The "What changed" summary builder (spec 054, T043): pure, from review.json plus the pinned master."""
import json
import logging

from core import cv_summary, master_cv as mc

import cv_flow as F

SENT = "SENTINEL-054-SUMMARY"


def master():
    return mc.from_legacy(F.load("master_cv", "legacy_master.json"))


def review_for(m, *, drop_role=0, keep_bullets=1):
    """A synthetic review.json: the master's roles (one left out, bullets trimmed), a written title and profile."""
    roles = []
    for i, r in enumerate(m["roles"]):
        if i == drop_role:
            continue
        roles.append({"title": r["title"], "dates": r["dates"], "sub": r["sub"],
                      "bullets": [b["text"] for b in r["bullets"][:keep_bullets]]})
    return {
        "contact_profile": "swiss",
        "cv": {"title": "Written Title", "profile": f"Written profile {SENT}", "roles": roles,
               "competencies": [[c["label"], c["text"]] for c in m["competencies"][:1]],
               "education": [[e["label"], e["text"]] for e in m["education"]],
               "contact": "CH", "filename": "x"},
        "fit_analysis": {"fit_recap": "Recap", "angle": "Angle", "gaps": ["Gap one", "Gap two"]},
        "uncovered_gaps": ["Gap one", "Gap two"],
        "revision_diff": [{"path": "profile", "before": "old", "after": "new"}],
        "failed_lint": [], "critique_unresolved": False,
        "identity": {"full_name": SENT}, "contact_block": {"phone": SENT}, "photo": SENT,
    }


def test_roles_are_kept_or_left_out_with_bullet_counts():
    m = master()
    s = cv_summary.build_summary(review_for(m), 3, m)
    assert s["master_version"] == 3
    by = {r["title"]: r for r in s["roles"]}
    assert by[m["roles"][0]["title"]]["kept"] is False and by[m["roles"][0]["title"]]["bullets_kept"] == 0
    kept = by[m["roles"][1]["title"]]
    assert kept["kept"] is True and kept["bullets_kept"] == 1 and kept["bullets_total"] == len(m["roles"][1]["bullets"])


def test_competencies_and_education_are_kept_or_left_out():
    m = master()
    s = cv_summary.build_summary(review_for(m), 1, m)
    assert [c["kept"] for c in s["competencies"]] == [True] + [False] * (len(m["competencies"]) - 1)
    assert all(e["kept"] for e in s["education"] if e["title"] in {x["label"] for x in m["education"]})


def test_written_for_this_job_and_the_fit_block():
    m = master()
    s = cv_summary.build_summary(review_for(m), 1, m)
    assert s["written"] == {"title": "Written Title", "profile": f"Written profile {SENT}"}
    assert s["contact_profile"] == "swiss"
    assert s["not_claimed"] == ["Gap one", "Gap two"]
    assert s["fit"] == {"recap": "Recap", "angle": "Angle", "gaps": ["Gap one", "Gap two"]}
    assert s["revision_diff"] == [{"path": "profile", "before": "old", "after": "new"}]


def test_optional_items_added_are_named():
    m = master()
    opt = {"id": "opt", "title": "Optional Role", "dates": "2000", "sub": "x",
           "bullets": [{"id": "b", "text": "Did a thing", "use": "optional"}]}
    m["optional_roles"] = [opt]
    r = review_for(m)
    r["cv"]["roles"].append({"title": "Optional Role", "dates": "2000", "sub": "x", "bullets": ["Did a thing"]})
    s = cv_summary.build_summary(r, 1, m)
    assert s["optional_added"] == ["Optional Role"]


def test_it_never_carries_identity_contact_block_or_photo():
    m = master()
    text = json.dumps(cv_summary.build_summary(review_for(m), 1, m))
    for key in ("identity", "contact_block", "photo"):
        assert f'"{key}"' not in text
    assert SENT in text                                  # the profile text is document data, kept
    assert f"full_name" not in text and '"phone"' not in text


def test_a_review_without_a_cv_gives_a_minimal_summary():
    s = cv_summary.build_summary({"contact_profile": "french"}, 2, None)
    assert s["master_version"] == 2 and s["contact_profile"] == "french"
    assert s["roles"] == [] and s["written"] == {"title": None, "profile": None}


def test_building_a_summary_logs_nothing(caplog):
    caplog.set_level(logging.DEBUG)
    m = master()
    cv_summary.build_summary(review_for(m), 1, m)
    assert caplog.records == []


def test_every_note_is_listed_with_who_raised_it_and_a_plain_status():
    """CTO R6: the owner's notes and the reviewer's notes, none silent."""
    r = review_for(master())
    r["notes_checklist"] = [
        {"text": "Delete the Beta experience", "status": "applied", "source": "reject",
         "result": {"status": "applied", "reason": ""}},
        {"text": "Delete the PM experience", "status": "ambiguous", "source": "reject",
         "result": {"status": "ambiguous", "reason": "More than one item matches.", "candidates": ["A PM", "B PM"]}},
        {"text": "Shorten the profile to one line", "status": "not_applied", "source": "reject",
         "result": {"status": "not_applied", "reason": "The profile is 250 characters, over the limit of 100."}},
        {"text": "make it sound more confident", "status": "unverified", "source": "reject"},
        {"text": 'remove "synergy"', "status": "open", "source": "critique"},
        {"text": 'remove "leverage"', "status": "applied", "source": "critique"},
    ]
    notes = cv_summary.build_summary(r, 2, master())["notes"]
    assert [(n["by"], n["status"]) for n in notes] == [
        ("you", "applied"), ("you", "ambiguous"), ("you", "not_applied"), ("you", "not_checked"),
        ("reviewer", "not_applied"), ("reviewer", "applied")]
    assert notes[1]["candidates"] == ["A PM", "B PM"]
    assert "250 characters" in notes[2]["reason"]
    assert notes[0]["text"] == "Delete the Beta experience"


def test_a_review_without_notes_has_an_empty_list():
    assert cv_summary.build_summary(review_for(master()), 2, master())["notes"] == []


def test_the_summary_carries_one_finding_per_failed_check_and_an_empty_acknowledged_list():
    r = review_for(master())
    r["lint"] = [{"id": "unsupported_terms", "status": "fail", "detail": "zeppelin"},
                 {"id": "em_dash", "status": "pass", "detail": ""}]
    r["cv"]["profile"] = "Flew a zeppelin"
    s = cv_summary.build_summary(r, 2, master())
    assert [f["id"] for f in s["findings"]] == ["unsupported_terms:zeppelin"]
    assert s["findings"][0]["field"] == "profile" and s["acknowledged"] == []
