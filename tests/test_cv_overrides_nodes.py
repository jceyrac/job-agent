"""tailor_cv with revision notes (spec 054 addition): overrides, limits, no silent notes, no em dash."""
import json
from unittest.mock import patch

from core.cv_agent import overrides as ov
from core.cv_agent.nodes import tailor_cv
from core.cv_agent.select import select_cv
from tests.test_cv_overrides import MASTER, REQ, current

LONG = "Product leader across payments and APIs. " * 18          # about 750 characters


def state(notes, prior=None, overrides=None, items=None):
    cv = prior or {**current(), "title": "T", "profile": LONG}
    return {
        "job": {"title": "PM", "company": "X", "url": "https://x/j"}, "description_text": "d",
        "requirements": REQ, "fit_analysis": {"gaps": []}, "cv_content": cv,
        "overrides": overrides or {},
        "note_items": items if items is not None else [{"text": t, "status": "open", "source": "reject"} for t in notes],
    }


def run(st, replies):
    calls = []

    def fake(messages, **kw):
        calls.append(messages)
        return replies.pop(0)

    with patch("core.cv_agent.nodes.load_master", return_value=MASTER), \
         patch("core.cv_agent.nodes.llm.call", side_effect=fake), \
         patch("core.cv_agent.nodes._job_context_str", return_value="ctx"):
        return tailor_cv(st), calls


def status_of(out, text):
    return next(i for i in out["note_items"] if i["text"] == text)


def test_a_delete_note_removes_the_role_in_the_next_version_and_is_marked_applied():
    out, _ = run(state(["Delete the Beta experience"]), ['{"title": "T", "profile": "P"}'])
    assert not any(r["title"] == "Old PM" for r in out["cv_content"]["roles"])
    assert out["overrides"]["exclude_roles"] == ["Old PM||2020 – 2022"]
    assert status_of(out, "Delete the Beta experience")["status"] == "applied"


def test_overrides_accumulate_over_revisions():
    first, _ = run(state(["Delete the Beta experience"]), ['{"title": "T", "profile": "P"}'])
    second, _ = run(state(["Remove the Analytics competency"], prior=first["cv_content"], overrides=first["overrides"]),
                    ['{"title": "T", "profile": "P"}'])
    assert set(second["overrides"]) == {"exclude_roles", "exclude_competencies"}
    assert not any(r["title"] == "Old PM" for r in second["cv_content"]["roles"])


def test_a_note_that_cannot_be_applied_says_why_and_is_never_silent():
    out, _ = run(state(["Delete the Zeppelin experience"]), ['{"title": "T", "profile": "P"}'])
    it = status_of(out, "Delete the Zeppelin experience")
    assert it["status"] == "not_found" and it["result"]["reason"]
    amb, _ = run(state(["Delete the PM experience"]), ['{"title": "T", "profile": "P"}'])
    it = status_of(amb, "Delete the PM experience")
    assert it["status"] == "ambiguous" and len(it["result"]["candidates"]) >= 2


def test_unmatched_lines_go_to_the_closed_classifier_once():
    classify = json.dumps([{"op": "exclude", "target": "beta"}])
    out, calls = run(state(["get Beta out of there"]), [classify, '{"title": "T", "profile": "P"}'])
    assert status_of(out, "get Beta out of there")["status"] == "applied"
    assert not any(r["title"] == "Old PM" for r in out["cv_content"]["roles"])
    assert len(calls) == 2 and "closed" in calls[0][0]["content"].lower()


def test_a_line_the_classifier_cannot_place_is_not_understood_and_still_reaches_the_writer_as_text():
    out, calls = run(state(["make it sound more confident"]), ['[null]', '{"title": "T", "profile": "P"}'])
    assert "note_items" not in out                     # text-only note stays open: the writer sees it, the lint verifier reports it
    assert "make it sound more confident" in calls[-1][1]["content"]


def test_shorten_sets_an_explicit_limit_and_retries_once():
    short = "Payments PM."
    out, calls = run(state(["Shorten the profile to one line"]),
                     [json.dumps({"title": "T", "profile": LONG}), json.dumps({"title": "T", "profile": short})])
    assert out["cv_content"]["profile"] == short
    assert status_of(out, "Shorten the profile to one line")["status"] == "applied"
    assert f"{ov.LINE_CHARS} characters" in calls[0][1]["content"]
    assert "over the limit" in calls[1][1]["content"].lower()
    assert f"at most {int(ov.LINE_CHARS * 0.85)} characters" in calls[1][1]["content"]     # aims under the limit
    assert out["overrides"]["limits"]["profile"] == ov.LINE_CHARS


def test_if_the_retry_is_still_too_long_the_note_is_reported_not_applied():
    out, _ = run(state(["Shorten the profile to one line"]),
                 [json.dumps({"title": "T", "profile": LONG}), json.dumps({"title": "T", "profile": LONG})])
    it = status_of(out, "Shorten the profile to one line")
    assert it["status"] == "not_applied" and "characters" in it["result"]["reason"]


def test_the_limit_persists_for_later_revisions():
    out, calls = run(state(["Remove the Analytics competency"], overrides={"limits": {"profile": 100}}),
                     [json.dumps({"title": "T", "profile": "Short."})])
    assert "100 characters" in calls[0][1]["content"]


def test_no_em_dash_survives_in_llm_written_text_even_when_the_model_ignores_the_ban():
    out, _ = run(state([]), ['{"title": "Senior PM — Payments", "profile": "Led APIs — and teams."}'])
    assert "—" not in out["cv_content"]["title"] + out["cv_content"]["profile"]
    assert out["cv_content"]["title"] == "Senior PM | Payments"
    assert out["cv_content"]["profile"] == "Led APIs, and teams."


def test_the_writer_prompt_bans_the_long_dash_and_states_that_owner_limits_win():
    from core.cv_agent.prompts import TAILOR_CV_PROMPT
    assert "U+2014" in TAILOR_CV_PROMPT or "em dash" in TAILOR_CV_PROMPT.lower()
    assert "owner" in TAILOR_CV_PROMPT.lower()


def test_without_revision_notes_the_output_matches_the_old_behaviour():
    st = {"job": {"title": "PM", "company": "X", "url": "u"}, "description_text": "d", "requirements": REQ,
          "fit_analysis": {"gaps": []}}
    out, _ = run(st, ['{"title": "T", "profile": "P"}'])
    exp, _ = select_cv(MASTER, REQ, [])
    assert out["cv_content"] == {"title": "T", "profile": "P", **exp}
    assert "overrides" not in out or out["overrides"] == {}


def test_the_lint_node_keeps_statuses_decided_by_overrides():
    from core.cv_agent import nodes
    src = open(nodes.__file__).read()
    assert 'item.get("result")' in src
