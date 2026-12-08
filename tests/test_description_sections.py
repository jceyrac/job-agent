"""Deterministic section split + key facts (spec 050, T003/T004/T007/T013)."""
from core.description_sections import (
    extract_key_facts,
    load_vocabulary,
    split_flat_text,
    split_sections,
)


def test_split_en():
    md = (
        "## About the role\nWe are a startup.\n\n"
        "## Responsibilities\n- Ship the roadmap\n- Own the backlog\n\n"
        "## Requirements\n- 5+ years PM"
    )
    s = split_sections(md)
    assert "We are a startup." in s["about_the_role"]
    assert "Ship the roadmap" in s["responsibilities"]
    assert "5+ years PM" in s["requirements"]


def test_split_fr_and_de():
    fr = split_sections("## Missions\n- Livrer\n\n## Prérequis\n- 5 ans")
    assert "Livrer" in fr["responsibilities"]
    assert "5 ans" in fr["requirements"]

    de = split_sections("## Aufgaben\n- Liefern\n\n## Anforderungen\n- 5 Jahre")
    assert "Liefern" in de["responsibilities"]
    assert "5 Jahre" in de["requirements"]


def test_intro_is_about_the_role():
    s = split_sections("We build payments.\n\n## Requirements\n- Rust")
    assert "We build payments." in s["about_the_role"]


def test_unrecognized_heading_goes_to_other():
    s = split_sections("## The team\nAlice and Bob\n\n## Requirements\n- Rust")
    assert "The team" in s["other"]
    assert "Alice and Bob" in s["other"]
    assert "Rust" in s["requirements"]


def test_determinism():
    md = "## Responsibilities\n- Ship\n\n## Requirements\n- Rust\n\n## Nice to have\n- Go"
    assert split_sections(md) == split_sections(md)


def test_no_headings_is_about_the_role():
    s = split_sections("A single paragraph with no headings.")
    assert "A single paragraph with no headings." in s["about_the_role"]


def test_flat_text_conservative_split():
    s = split_flat_text("We are hiring.\n\nRequirements: 5 years PM.\n\nBenefits: health.")
    assert "5 years PM" in s.get("requirements", "")
    assert "health" in s.get("benefits", "")


def test_flat_text_no_false_positive():
    # "requirements" mid-sentence must NOT become a section heading.
    s = split_flat_text("This role meets the requirements of the job description.")
    assert "requirements" not in s


def test_extract_key_facts_salary_range():
    facts = extract_key_facts("Compensation: CHF 120k–160k per year.")
    assert facts["salary_range"] == "CHF 120k–160k"


def test_extract_key_facts_salary_range_no_stray_comma():
    # "€ 90,000,–120,000" (German trailing separator) → "€90,000–120,000".
    facts = extract_key_facts("Compensation: € 90,000,–120,000 per year.")
    assert facts["salary_range"] == "€90,000–120,000"


def test_extract_key_facts_fr_de_salary():
    assert "salary_range" in extract_key_facts("Salaire : 120.000 € par an")
    assert "salary_range" in extract_key_facts("Gehalt: EUR 90.000")


def test_extract_key_facts_small_budget_not_salary():
    # "€500 per year learning budget" / "€50 per person" are benefits, not a salary.
    facts = extract_key_facts(
        "€500 per year learning budget. Team events with €50 per person per month."
    )
    assert "salary_range" not in facts


def test_extract_key_facts_salary_sized_kept():
    assert extract_key_facts("Salary: €120,000 per year.")["salary_range"] == "€120,000"
    assert "salary_range" in extract_key_facts("Compensation: €5000/month")
    assert extract_key_facts("Comp: £90k + equity.")["salary_range"] == "£90k"


def test_extract_key_facts_languages_seniority():
    facts = extract_key_facts("Senior PM. Fluent in English and French.")
    assert facts["seniority"] == "Senior"
    assert set(facts["languages"]) >= {"english", "french"}


def test_extract_key_facts_seniority_clean_labels():
    assert extract_key_facts("Junior PM role.")["seniority"] == "Junior"
    assert extract_key_facts("Mid-level PM role.")["seniority"] == "Mid"
    assert extract_key_facts("Lead Product Manager.")["seniority"] == "Lead"
    assert extract_key_facts("Head of Product.")["seniority"] == "Head of"
    assert extract_key_facts("Director of Product.")["seniority"] == "Director"


def test_extract_key_facts_absent_not_emitted():
    facts = extract_key_facts("A short posting with no salary or dates.")
    assert "salary_range" not in facts
    assert "start_date" not in facts


def test_vocabulary_loads_and_maps():
    vocab = load_vocabulary()
    assert "responsibilities" in vocab
    assert "missions" in vocab["responsibilities"]
    # The fixtures run against the real file, not a hard-coded copy.
    assert any("aufgaben" in p for p in vocab["responsibilities"])


# Real JobSpy Markdown shape — bold section titles, not `##` headings (K1).
LINKEDIN_MD = (
    "**About the job**\nWe are hiring a Product Manager to own our core product.\n\n"
    "**What you'll do**\n- Own the roadmap\n- Ship features with engineering\n\n"
    "**What we're looking for**\n- 5+ years of PM experience\n- Strong analytics\n\n"
    "**Benefits**\n- Competitive salary\n- Health insurance"
)

INDEED_MD = (
    "**Job Description**\nWe are looking for a Senior Product Manager.\n\n"
    "**Responsibilities**\n- Define product strategy\n- Work across teams\n\n"
    "**Qualifications**\n- 8+ years in product management\n- Excellent communication"
)


def test_split_bold_title_linkedin():
    s = split_sections(LINKEDIN_MD)
    assert "Own the roadmap" in s["responsibilities"]
    assert "5+ years of PM experience" in s["requirements"]
    assert "Competitive salary" in s["benefits"]
    assert "We are hiring a Product Manager" in s["about_the_role"]


def test_split_bold_title_indeed():
    s = split_sections(INDEED_MD)
    assert "Define product strategy" in s["responsibilities"]
    assert "8+ years in product management" in s["requirements"]


def test_bold_title_with_colon_stripped():
    s = split_sections("**Requirements:**\n- Rust\n\n**Nice to have:**\n- Go")
    assert "Rust" in s["requirements"]
    assert "Go" in s["nice_to_have"]


def test_inline_bold_not_a_heading():
    s = split_sections("We need **5 years** of experience, not a section title.")
    assert "requirements" not in s
    assert "5 years" in s["about_the_role"]
