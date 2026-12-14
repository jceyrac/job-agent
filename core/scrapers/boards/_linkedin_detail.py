"""Detail-fetch adapter for LinkedIn (spec 051, research R3 / O1).

jobspy 1.5.0 has no public "fetch this job's description" call: `fetch_description`
fetches one page per result unconditionally. To fetch descriptions only for
postings we do not already have, this module drives jobspy's own private
`LinkedIn._fetch_details(job_id)` (one GET, no pause, no retry) so `description`
and `description_md` stay byte-identical to what every stored row already holds.

The coupling is deliberate and guarded: `requirements.txt` pins
`python-jobspy==1.5.0` and `tests/test_linkedin_detail_contract.py` fails if the
private surface used here changes. jobspy never raises on a refusal (it returns
`{}` and warns), so the injected session is wrapped to record the HTTP status
itself; the verdict is decided from the status, never from a message text.

Timeouts are asymmetric on purpose (do not "fix"): a description timeout is a
refusal and gets one repeat, because the detail GET is synchronous and nothing is
left running when it times out; a listing timeout (scrape_with_timeout abandons a
worker thread that may still be requesting) stops the run at once, with no repeat.

Pure: no database, no config (Constitution VIII).
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse

REFUSAL_STATUSES = (403, 429)
REQUEST_TIMEOUT_SECONDS = 20


@dataclass
class DetailResult:
    status: str                       # "ok" | "refused" | "failed"
    description_md: str | None = None
    http_status: int | None = None
    detail: str | None = None


class RecordingSession:
    """Delegates to a requests-like session and remembers the last response."""

    def __init__(self, inner, timeout: float = REQUEST_TIMEOUT_SECONDS):
        self._inner = inner
        self._timeout = timeout
        self.last_status: int | None = None
        self.last_url: str | None = None
        self.last_exc: BaseException | None = None

    def get(self, url, **kwargs):
        self.last_status, self.last_url, self.last_exc = None, None, None
        kwargs.setdefault("timeout", self._timeout)
        try:
            response = self._inner.get(url, **kwargs)
        except BaseException as exc:   # re-raised: jobspy's own handler decides
            self.last_exc = exc
            raise
        self.last_status = response.status_code
        self.last_url = getattr(response, "url", None)
        return response

    def __getattr__(self, name):
        return getattr(self._inner, name)


def classify(session: RecordingSession, fields: dict) -> DetailResult:
    """Turn jobspy's `_fetch_details` result plus the recorded status into a verdict."""
    status = session.last_status
    if status in REFUSAL_STATUSES:
        return DetailResult("refused", None, status, f"HTTP {status}")
    exc = session.last_exc
    if exc is not None:
        name = type(exc).__name__
        verdict = "refused" if "Timeout" in name else "failed"   # a timeout is a throttling symptom (O7)
        return DetailResult(verdict, None, None, f"{name}: {exc}"[:200])
    if fields and fields.get("description"):
        return DetailResult("ok", str(fields["description"]), status)
    path = urlparse(session.last_url or "").path
    if status == 200 and session.last_url and not path.startswith("/jobs/view/"):
        return DetailResult("refused", None, status, f"redirected to {path} (auth wall)")
    return DetailResult("failed", None, status, "no description on the page")


class JobspyDetailFetcher:
    """Callable `fetcher(job_id) -> DetailResult`; one HTTP GET per call."""

    def __init__(self, timeout: float = REQUEST_TIMEOUT_SECONDS):
        self._timeout = timeout
        self._linkedin = None
        self._session: RecordingSession | None = None

    def _build(self):
        from jobspy.linkedin import LinkedIn
        from jobspy.linkedin.constant import headers
        from jobspy.model import ScraperInput, Site
        from jobspy.util import RequestsRotating, create_session

        scraper_input = ScraperInput(site_name=[Site.LINKEDIN], fetch_description=True, verbose=0)
        inner = create_session(RequestsRotating([], clear_cookies=True), scraper_input, headers)
        self._session = RecordingSession(inner, self._timeout)
        self._linkedin = LinkedIn()
        self._linkedin.session = self._session
        self._linkedin.scraper_input = scraper_input

    def __call__(self, job_id: str) -> DetailResult:
        if self._linkedin is None:
            self._build()
        self._linkedin.warnings.clear()
        fields = self._linkedin._fetch_details(str(job_id))
        return classify(self._session, fields)
