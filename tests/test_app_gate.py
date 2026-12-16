"""Gate 1 answered automatically from the app (spec 054, T022; research R4). Pure, no I/O."""
import pytest

from core.cv_agent import app_gate as g

OK = {"score": 8, "fit_analysis": {"fit_recap": "r"}, "proposed_profile": "swiss",
      "contact_profile_source": "country", "contact_profile_flag": None,
      "job_title": "Product Manager", "job_company": "Acme"}


def payload(**kw):
    return {**OK, **kw}


def test_clean_payload_is_answered_proceed_with_the_directions():
    r = g.decide_analysis(payload(), "emphasise payments")
    assert r == {"stop": False, "decision": {
        "decision": "proceed", "user_directives": "emphasise payments", "title_override": ""}}


def test_no_directions_is_an_empty_string():
    assert g.decide_analysis(payload(), None)["decision"]["user_directives"] == ""


@pytest.mark.parametrize("blank", ["", "   ", None])
def test_blank_title_stops_and_names_only_title(blank):
    r = g.decide_analysis(payload(job_title=blank), "")
    assert r == {"stop": True, "fields": ["title"]}


@pytest.mark.parametrize("blank", ["", "  ", None])
def test_blank_company_stops_and_names_only_company(blank):
    assert g.decide_analysis(payload(job_company=blank), "") == {"stop": True, "fields": ["company"]}


@pytest.mark.parametrize("flag", ["mixed_locations", "unknown_country"])
def test_contact_flag_stops_for_the_contact_profile(flag):
    r = g.decide_analysis(payload(contact_profile_flag=flag, proposed_profile="french"), "")
    assert r == {"stop": True, "fields": ["contact_profile"]}


def test_all_problems_are_one_stop_with_every_field_in_a_fixed_order():
    r = g.decide_analysis(payload(job_title="", job_company="", contact_profile_flag="mixed_locations"), "")
    assert r == {"stop": True, "fields": ["title", "company", "contact_profile"]}


def test_a_missing_score_is_not_a_stop():
    assert g.decide_analysis(payload(score=None), "")["stop"] is False
    p = payload()
    del p["score"]
    assert g.decide_analysis(p, "")["stop"] is False


def test_the_owner_fixes_resolve_the_stop_and_ride_in_the_resume_dict():
    p = payload(job_title="", job_company="", contact_profile_flag="unknown_country", proposed_profile="french")
    r = g.decide_analysis(p, "short", {"title": " PM ", "company": "Acme AG", "proposed_profile": "swiss"})
    assert r["stop"] is False
    assert r["decision"] == {"decision": "proceed", "user_directives": "short", "title_override": "",
                             "title": "PM", "company": "Acme AG", "proposed_profile": "swiss"}


def test_a_partial_fix_still_stops_on_what_is_left():
    p = payload(job_title="", job_company="", contact_profile_flag="mixed_locations")
    r = g.decide_analysis(p, "", {"company": "Acme"})
    assert r == {"stop": True, "fields": ["title", "contact_profile"]}


def test_an_invalid_profile_fix_does_not_count():
    p = payload(contact_profile_flag="mixed_locations")
    assert g.decide_analysis(p, "", {"proposed_profile": "klingon"})["stop"] is True


def test_fixes_for_non_blank_fields_are_still_carried_when_given():
    r = g.decide_analysis(payload(), "", {"company": "Acme Holding"})
    assert r["decision"]["company"] == "Acme Holding" and "title" not in r["decision"]


def test_stop_never_produces_abort():
    for p in (payload(job_title=""), payload(job_company=""), payload(contact_profile_flag="mixed_locations")):
        r = g.decide_analysis(p, "")
        assert "decision" not in r and r["stop"] is True
    # nothing in the module can build an abort dict
    assert not hasattr(g, "abort_decision")


def test_decision_dict_is_exactly_what_analysis_gate_reads():
    """analysis_gate reads: decision, user_directives, title_override, proposed_profile, company, title."""
    r = g.decide_analysis(payload(job_title="", contact_profile_flag="mixed_locations"), "x",
                          {"title": "T", "proposed_profile": "french"})["decision"]
    assert set(r) <= {"decision", "user_directives", "title_override", "proposed_profile", "company", "title"}


def test_the_decision_does_not_mutate_its_inputs():
    p = payload(job_title="")
    before = dict(p)
    fixes = {"title": "T"}
    g.decide_analysis(p, "d", fixes)
    assert p == before and fixes == {"title": "T"}


# the CLI builds its dicts through the same builder, so the shapes cannot drift
def test_proceed_decision_builder_shapes():
    assert g.proceed_decision() == {"decision": "proceed", "user_directives": ""}
    assert g.proceed_decision("x", always_title_override=True) == {
        "decision": "proceed", "user_directives": "x", "title_override": ""}
    assert g.proceed_decision("x", title="T", company="C", proposed_profile="swiss", title_override="H") == {
        "decision": "proceed", "user_directives": "x", "title_override": "H",
        "title": "T", "company": "C", "proposed_profile": "swiss"}
