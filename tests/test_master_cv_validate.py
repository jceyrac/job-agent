"""Master CV save validation (spec 052, T004): FR-005 rules and lint cross-check."""

import copy
import json
import os

import pytest

from core import master_cv as mc
from core.cv_agent import lint, lint_config

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "master_cv", "legacy_master.json")
SENTINEL = "SENTINEL-052"


@pytest.fixture
def content():
    with open(FIXTURE, encoding="utf-8") as f:
        return mc.from_legacy(json.load(f))


def rules(errors):
    return {(e["path"], e["rule"]) for e in errors}


def test_fixture_master_is_valid(content):
    assert mc.validate(content) == []


def test_banned_phrases_equal_the_lint_config():
    assert list(mc.BANNED_PHRASES) == list(lint_config.BANNED_PHRASES)


def test_em_dash_refused_in_every_checked_field(content):
    d = "—"
    paths = []
    content["title"] += d
    paths.append("title")
    content["profile"] += d
    paths.append("profile")
    content["competencies"][0]["label"] += d
    content["competencies"][1]["text"] += d
    content["roles"][0]["title"] += d
    content["roles"][0]["sub"] += d
    content["roles"][1]["bullets"][0]["text"] += d
    content["optional_roles"][0]["bullets"][0]["text"] += d
    content["education"][0]["label"] += d
    content["education"][1]["text"] += d
    content["languages"][0]["text"] += d
    errs = mc.validate(content)
    got = {e["path"] for e in errs if e["rule"] == "em_dash"}
    assert got >= {"title", "profile", "competencies[0].label", "competencies[1].text", "roles[0].title",
                   "roles[0].sub", "roles[1].bullets[0]", "optional_roles[0].bullets[0]",
                   "education[0].label", "education[1].text", "languages[0].text"}


def test_en_dash_in_dates_is_fine_and_notes_are_not_checked(content):
    content["notes"] = "note with — dash and - spaced"
    assert mc.validate(content) == []


def test_spaced_dash_is_not_checked_on_save(content):
    """PO 2026-12-15 (OP5 revised): a recommendation, not a rule. Nothing is refused or reported."""
    content["profile"] = "one - two"
    content["competencies"][0]["text"] = "a – b"
    content["roles"][0]["bullets"][0]["text"] = "x - y"
    content["optional_roles"][0]["bullets"][1]["text"] = "x - y"
    content["roles"][0]["sub"] = "Employer - City"
    assert mc.validate(content) == []


@pytest.mark.parametrize("dates,ok", [
    ("Jan 2021 – Sep 2021", True), ("Jan 2024 – Present", True),
    ("2021 – Present", True), ("2021 – 2022", True), ("Jan 2021 – 2022", True), ("2021 – Sep 2022", True),
    ("Jan 2021 - Sep 2021", False), ("Jan 2024 – present", False),
    ("January 2021 – Sep 2021", False), ("Jan 2021", False), ("2021", False), ("21 – 22", False),
    ("2021 – ", False), ("Jan 2021 – Present now", False),
])
def test_dates_rule(content, dates, ok):
    content["roles"][0]["dates"] = dates
    assert (not any(e["rule"] == "dates" for e in mc.validate(content))) is ok


def test_competencies_at_most_ten(content):
    base = content["competencies"][0]
    content["competencies"] = [dict(base, id=f"c{i:07d}", label=f"L{i}", text=f"T{i}") for i in range(10)]
    assert mc.validate(content) == []
    content["competencies"].append(dict(base, id="c9999999", label="L", text="T"))
    errs = mc.validate(content)
    assert [e["message"] for e in errs if e["rule"] == "competencies_max"] == ["At most 10 competencies (you have 11)."]


def test_required_fields_and_interests_and_roles(content):
    content["title"] = " "
    content["roles"][0]["dates"] = ""
    content["interests"] = []
    content["competencies"][0]["label"] = ""
    errs = rules(mc.validate(content))
    assert ("title", "required") in errs and ("roles[0].dates", "required") in errs
    assert ("interests", "required") in errs and ("competencies[0]", "required") in errs
    content["roles"] = []
    assert ("roles", "required") in rules(mc.validate(content))


def test_banned_phrase_refused(content):
    content["profile"] = "I am Fully Willing To Relocate."
    assert ("profile", "banned_phrase") in rules(mc.validate(content))


def test_duplicate_ids_refused(content):
    content["roles"][1]["id"] = content["roles"][0]["id"]
    assert any(e["rule"] == "structure" for e in mc.validate(content))


def test_errors_never_echo_the_submitted_text(content):
    content["profile"] = f"{SENTINEL} — and - dashes"
    content["roles"][0]["dates"] = SENTINEL
    blob = json.dumps(mc.validate(content))
    assert SENTINEL not in blob


def test_import_report_is_zero_for_a_clean_master_and_counts_per_rule(content):
    assert mc.rule_counts(mc.validate(content)) == {}
    content["profile"] = "a - b — c"
    content["roles"][0]["dates"] = "bad"
    assert mc.rule_counts(mc.validate(content)) == {"dates": 1, "em_dash": 1}


# ── cross-check against the lint (the two rule sets must not drift) ─────────

def _rendered(content):
    """The shape the lint reads, with every bullet included (selection may pick any)."""
    legacy = mc.to_legacy(content)
    data = copy.deepcopy(legacy)
    for key in ("roles", "optional_roles"):
        for r in data[key]:
            r["bullets"] = list(r["bullets"]) + legacy.get("optional_bullets", {}).get(r["title"], [])
    data["roles"] = data["roles"] + data["optional_roles"]
    return data


def test_a_valid_master_renders_a_cv_the_lint_accepts(content):
    data = _rendered(content)
    assert lint._check_em_dash(data)["status"] == "pass"
    assert lint._check_spaced_dash(data, mc.to_legacy(content))["status"] == "pass"


def test_master_text_with_a_spaced_dash_never_trips_the_lint(content):
    """The lint ignores exact master strings (otherwise an unrepairable retry loop)."""
    content["roles"][0]["bullets"][0]["text"] = "Led 0 to 1 - from MVP"
    content["competencies"][0]["text"] = "Strategy – roadmap"
    legacy = mc.to_legacy(content)
    data = _rendered(content)
    assert lint._check_spaced_dash(data, legacy)["status"] == "pass"
    assert lint._check_spaced_dash(data)["status"] == "fail"          # without the master: still a failure


def test_llm_written_title_and_profile_are_still_checked(content):
    legacy = mc.to_legacy(content)
    data = _rendered(content)
    data["profile"] = "Product leader - fintech"                       # not a master string
    assert lint._check_spaced_dash(data, legacy)["status"] == "fail"
    data = _rendered(content)
    data["title"] = "Head of Product - Web3"
    assert lint._check_spaced_dash(data, legacy)["status"] == "fail"


@pytest.mark.parametrize("mutate,check,rule", [
    (lambda c: c["roles"][0]["bullets"][0].update(text="a — b"), lint._check_em_dash, "em_dash"),
    (lambda c: c["competencies"][0].update(text="a — b"), lint._check_em_dash, "em_dash"),
    (lambda c: c["education"][0].update(text="a — b"), lint._check_em_dash, "em_dash"),
    (lambda c: c.update(profile="a — b"), lint._check_em_dash, "em_dash"),
])
def test_what_the_lint_rejects_the_save_refuses(content, mutate, check, rule):
    mutate(content)
    assert check(_rendered(content))["status"] == "fail"
    assert any(e["rule"] == rule for e in mc.validate(content))
