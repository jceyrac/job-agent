"""Regression tests for spec 036b Phase 1b (US9 "select, don't write")."""

from unittest.mock import patch

from core.cv_agent.nodes import tailor_cv
from core.cv_agent.select import select_cv


MASTER = {
    "roles": [
        {"title": "Current PM", "dates": "2023 – Present", "sub": "Acme",
         "bullets": ["led roadmap", "shipped payments API", "grew adoption",
                     "built team", "owned P&L", "extra bullet"]},
        {"title": "Old PM", "dates": "2020 – 2022", "sub": "Beta",
         "bullets": ["b1", "b2", "b3", "b4", "b5", "b6"]},
        {"title": "Older PM", "dates": "2018 – 2019", "sub": "Gamma",
         "bullets": ["c1", "c2", "c3"]},
        {"title": "Oldest PM", "dates": "2016 – 2017", "sub": "Delta",
         "bullets": ["d1", "d2", "d3"]},
    ],
    "competencies": [
        ["Product", "roadmap, discovery"],
        ["Payments", "PSD2, APIs"],
        ["Leadership", "teams, hiring"],
        ["Analytics", "metrics, SQL"],
        ["Delivery", "agile, scrum"],
        ["Domains", "fintech, SaaS"],
        ["Extra", "misc"],
    ],
    "education": [["MSc", "Computer Science"]],
    "languages": [["English", "Fluent"]],
    "interests": [["Tech", "AI"]],
}


def _req(ats, crit=None):
    return {"ats_keywords": ats, "critical_requirements": crit or []}


def test_select_cv_verbatim_and_caps():
    cv, sel = select_cv(MASTER, _req(["payments"]))
    roles = cv["roles"]
    assert [r["title"] for r in roles] == ["Current PM", "Old PM", "Older PM", "Oldest PM"]
    # caps: 5 / 4 / 4 / 2
    assert len(roles[0]["bullets"]) == 5
    assert len(roles[1]["bullets"]) == 4
    assert len(roles[2]["bullets"]) == 3  # only 3 available
    assert len(roles[3]["bullets"]) == 2
    # every selected bullet is an exact master string of its role
    for r in roles:
        master_bullets = next(m["bullets"] for m in MASTER["roles"] if m["title"] == r["title"])
        for b in r["bullets"]:
            assert b in master_bullets
    # competencies capped at 6, all verbatim
    assert len(cv["competencies"]) == 6
    assert all(list(c) in MASTER["competencies"] for c in cv["competencies"])
    # education/languages/interests verbatim
    assert cv["education"] == MASTER["education"]
    assert cv["languages"] == MASTER["languages"]
    assert cv["interests"] == MASTER["interests"]


def test_select_cv_scoring_orders_by_relevance():
    cv, _ = select_cv(MASTER, _req(["payments"]))
    bullets = cv["roles"][0]["bullets"]
    # the payments bullet scores highest → first; the lowest-scoring bullet is dropped by the cap.
    assert bullets[0] == "shipped payments API"
    assert "extra bullet" not in bullets


def test_select_cv_deterministic():
    a, _ = select_cv(MASTER, _req(["payments"]))
    b, _ = select_cv(MASTER, _req(["payments"]))
    assert a == b


def test_select_cv_remove_note_deselects():
    cv, _ = select_cv(MASTER, _req(["payments"]),
                      note_items=[{"text": 'remove "payments"', "status": "open", "source": "reject"}])
    for r in cv["roles"]:
        assert all("payments" not in b.lower() for b in r["bullets"])


def test_select_cv_add_note_selects():
    cv, _ = select_cv(MASTER, _req([]),
                      note_items=[{"text": 'add "roadmap"', "status": "open", "source": "reject"}])
    all_bullets = [b for r in cv["roles"] for b in r["bullets"]]
    assert any("roadmap" in b.lower() for b in all_bullets)


def test_select_cv_present_optional_role_first():
    master = {
        "roles": [
            {"title": "Past PM", "dates": "2020 – 2023", "sub": "Acme", "bullets": ["led roadmap"]},
        ],
        "competencies": [["Product", "roadmap"]],
        "education": [["MSc", "CS"]],
        "languages": [["English", "Fluent"]],
        "interests": [["Tech", "AI"]],
        "optional_roles": [
            {"title": "AI Product", "dates": "2025 – Present", "sub": "Independent",
             "bullets": ["built job-agent"]},
        ],
    }
    cv, _ = select_cv(master, _req(["agent"]))
    # the selected optional role with "Present" dates must be first (current_role_first)
    assert cv["roles"][0]["title"] == "AI Product"
    assert "present" in cv["roles"][0]["dates"].lower()


def test_tailor_cv_verbatim_factual_sections():
    state = {
        "job": {"title": "Product Manager", "company": "Acme", "url": "https://x/job"},
        "description_text": "desc",
        "requirements": {"ats_keywords": ["payments"], "critical_requirements": []},
        "fit_analysis": {"fit_recap": "ok", "angle": "payments", "gaps": []},
    }
    with patch("core.cv_agent.nodes.load_master", return_value=MASTER), \
         patch("core.cv_agent.nodes.llm.call", return_value='{"title": "T", "profile": "P"}'), \
         patch("core.cv_agent.nodes._job_context_str", return_value="ctx"):
        out = tailor_cv(state)
    cv = out["cv_content"]
    # LLM wrote title + profile only
    assert cv["title"] == "T"
    assert cv["profile"] == "P"
    # factual sections verbatim from master
    assert all(list(c) in MASTER["competencies"] for c in cv["competencies"])
    for r in cv["roles"]:
        m = next(x for x in MASTER["roles"] if x["title"] == r["title"])
        assert r["dates"] == m["dates"] and r["sub"] == m["sub"]
        assert all(b in m["bullets"] for b in r["bullets"])
    assert cv["education"] == MASTER["education"]
    assert cv["languages"] == MASTER["languages"]
    assert cv["interests"] == MASTER["interests"]
    # selection metadata present
    assert out["selection"]
