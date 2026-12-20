"""Spec 051 O1 guard: the detail adapter drives a private jobspy function.

These tests fail loudly in CI if jobspy is upgraded and the private surface the
adapter relies on changes, instead of failing in prod. No network.
"""
from __future__ import annotations

import inspect
import os
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "linkedin"


def test_requirements_pin_jobspy_150():
    reqs = (ROOT / "requirements.txt").read_text()
    assert "python-jobspy==1.5.0" in [ln.strip() for ln in reqs.splitlines()]


def _skip_unless_150():
    """Skip locally when jobspy 1.5.0 is absent; FAIL in CI (env CI set), where the
    workflow installs the pin, so an upgrade or a missing install is never silent."""
    import importlib.metadata as md
    try:
        v = md.version("python-jobspy")
    except md.PackageNotFoundError:
        v = None
    if v == "1.5.0":
        return
    msg = f"private-surface contract needs python-jobspy 1.5.0 (installed: {v})"
    if os.environ.get("CI"):
        pytest.fail(msg)
    pytest.skip(msg)


def test_private_surface_used_by_the_adapter_exists():
    _skip_unless_150()
    from jobspy.linkedin import LinkedIn
    from jobspy.linkedin.constant import headers  # noqa: F401
    from jobspy.model import ScraperInput, Site  # noqa: F401
    from jobspy.util import RequestsRotating, create_session  # noqa: F401

    sig = inspect.signature(LinkedIn._fetch_details)
    assert list(sig.parameters) == ["self", "job_id"], "LinkedIn._fetch_details signature changed"
    ln = LinkedIn()
    assert hasattr(ln, "warnings") and hasattr(ln, "error")


class _Resp:
    def __init__(self, status, text, url):
        self.status_code, self.text, self.url = status, text, url


class _Inner:
    headers: dict = {}

    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        if self.exc:
            raise self.exc
        return self.resp


def _fetch(inner, job_id="4111111111"):
    _skip_unless_150()
    from jobspy.linkedin import LinkedIn
    from jobspy.model import ScraperInput, Site
    from core.scrapers.boards._linkedin_detail import JobspyDetailFetcher, RecordingSession

    f = JobspyDetailFetcher()
    si = ScraperInput(site_name=[Site.LINKEDIN], fetch_description=True, verbose=0)
    f._session = RecordingSession(inner)
    f._linkedin = LinkedIn()
    f._linkedin.session, f._linkedin.scraper_input = f._session, si
    return f(job_id), inner


def test_adapter_returns_the_markdown_description_in_one_get():
    page = (FIXTURES / "job_page.html").read_text()
    res, inner = _fetch(_Inner(_Resp(200, page, "https://www.linkedin.com/jobs/view/4111111111")))
    assert res.status == "ok" and res.http_status == 200
    assert res.description_md.startswith("**Responsibilities**")
    assert "Own the roadmap" in res.description_md
    assert len(inner.calls) == 1 and inner.calls[0][0].endswith("/jobs/view/4111111111")
    assert inner.calls[0][1].get("timeout")      # the adapter adds a timeout jobspy lacks


def test_adapter_description_matches_a_full_jobspy_scrape():
    """Same page through jobspy's own scrape(fetch_description=True) gives the same text."""
    _skip_unless_150()
    import jobspy.linkedin as L
    from jobspy.linkedin import LinkedIn
    from jobspy.model import ScraperInput, Site

    page = (FIXTURES / "job_page.html").read_text()
    listing = (FIXTURES / "listing_page.html").read_text()

    class S:
        headers: dict = {}

        def get(self, url, params=None, **kw):
            if "seeMoreJobPostings" in url:
                return _Resp(200, listing, url)
            return _Resp(200, page, url)

    orig = L.create_session
    L.create_session = lambda session, si, headers=None: S()
    try:
        si = ScraperInput(site_name=[Site.LINKEDIN], search_term="pm", location="Switzerland",
                          results_wanted=5, fetch_description=True, verbose=0)
        posts = LinkedIn().scrape(si)
    finally:
        L.create_session = orig
    ref = next(p for p in posts if p.id == "li-4111111111")
    res, _ = _fetch(_Inner(_Resp(200, page, "https://www.linkedin.com/jobs/view/4111111111")))
    assert res.description_md == ref.description


@pytest.mark.parametrize("status", [429, 403])
def test_adapter_refusal_is_decided_from_the_status(status):
    res, _ = _fetch(_Inner(_Resp(status, "", "https://www.linkedin.com/jobs/view/1")))
    assert res.status == "refused" and res.http_status == status


def test_adapter_auth_wall_redirect_is_a_refusal():
    res, _ = _fetch(_Inner(_Resp(200, "<html></html>", "https://www.linkedin.com/authwall?x=1")))
    assert res.status == "refused"


def test_adapter_timeout_is_a_refusal_other_errors_are_failures():
    import requests
    res, _ = _fetch(_Inner(exc=requests.exceptions.Timeout("slow")))
    assert res.status == "refused"
    res, _ = _fetch(_Inner(exc=ValueError("boom")))
    assert res.status == "failed"


def test_adapter_page_without_description_is_a_failure():
    res, _ = _fetch(_Inner(_Resp(200, "<html><body>nothing</body></html>", "https://www.linkedin.com/jobs/view/1")))
    assert res.status == "failed"


def test_jobspy_scrape_jobs_accepts_offset_and_results_wanted():
    """Spec 057 T003 (research R1): the scraper pages with `offset` + `results_wanted=10`.

    Signature inspection only (no request): holds on the local 1.1.82 and on the pinned
    1.5.0. In 1.5.0 `offset` is the LinkedIn guest-search `start` value and a page is 10
    results, so one call with results_wanted=10 sends exactly one request. The Mac venv's
    1.1.82 rounds offset differently, which is why behaviour tests stub the library.
    """
    jobspy = pytest.importorskip("jobspy")
    params = inspect.signature(jobspy.scrape_jobs).parameters
    assert "offset" in params and "results_wanted" in params
