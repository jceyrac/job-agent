"""K1/T010 — JobSpy's Markdown is kept as `description_md` (not flattened)."""
import pandas as pd

from core.scrapers.boards._jobspy_helpers import dataframe_to_postings


def _df(description: str) -> pd.DataFrame:
    return pd.DataFrame([{
        "title": "Product Manager",
        "company": "Acme",
        "job_url": "https://example.com/job",
        "location": "Remote",
        "description": description,
        "min_amount": None,
        "max_amount": None,
        "currency": None,
        "date_posted": None,
        "work_from_home_type": "",
        "is_remote": True,
    }])


def test_jobspy_markdown_kept_as_description_md():
    md = "## Responsibilities\n- Ship the roadmap\n\n## Requirements\n- 5 years PM"
    postings = dataframe_to_postings(_df(md), "linkedin")
    assert len(postings) == 1
    p = postings[0]
    # description_md keeps the structure JobSpy produced.
    assert "## Responsibilities" in p.description_md
    assert "- Ship the roadmap" in p.description_md
    # description stays byte-identical to today's flattened output (the scorer,
    # cv_agent, dedup and parity read it).
    assert p.description == "Responsibilities - Ship the roadmap Requirements - 5 years PM"


def test_jobspy_empty_description():
    postings = dataframe_to_postings(_df(""), "indeed")
    assert postings[0].description_md is None
    assert postings[0].description is None


def test_jobspy_nan_description_guarded():
    # JobSpy returns NaN for a field it couldn't fetch (rate-limited) — must not raise.
    import math
    df = _df("## Responsibilities\n- Ship")
    df.at[0, "description"] = float("nan")
    postings = dataframe_to_postings(df, "linkedin")
    assert postings[0].description_md is None
    assert postings[0].description is None
