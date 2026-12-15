# Research: LinkedIn polite scraping

All jobspy facts are from **python-jobspy 1.5.0 as installed in the prod agent image** (read-only inspection, no LinkedIn traffic). The local `.venv` has 1.1.82 and must not be used as evidence. Repo facts are from the files named.

## R1 — How a LinkedIn refusal reaches our code

**Decision**: detect refusals from `df.attrs["errors"]["linkedin"]` (listing) and from the detail adapter's own result (description); never rely on an exception.

**Evidence**: `jobspy/util.py::check_status` raises `ValueError("response status code 429 (blocked: use a proxy)")` for 403 and 429. In `jobspy/linkedin/__init__.py` the listing request is wrapped in `try/except Exception → self.fail(str(e)); break`, which logs and sets `scraper.error`; a page with no job cards that is not the known empty page calls `self.fail("unexpected page with no jobs (blocked?)")`. `_fetch_details` catches everything and calls `self.warn(...)`, returning `{}`. `jobspy.scrape_jobs` ends with `jobs_df.attrs = {"errors": {site: error}, "warnings": {site: [..]}}`. Net: `scrape_jobs` **returns normally** (an empty or partial DataFrame) on a 429, which is why today's run kept going for 1,300 more requests.

**Alternatives**: parse logs (fragile); wrap the HTTP session (private).

## R2 — Listing-only calls

**Decision**: call `scrape_jobs(site_name=["linkedin"], search_term, location, results_wanted, hours_old=240, fetch_description=False, verbose=0)`; keep `hours_old` and results sizes (A4).

**Evidence**: `jobs_per_page = 10`, `max_results = 1000` (`linkedin/constant.py`); a search of 25 results is 3 pages, 15 is 2; jobspy sleeps `random.uniform(3, 7)` s between pages of one search (`delay = (3, 7)`). `linkedin_fetch_description` is deprecated since 1.2.0 (`fetch_description` replaces it; the pydantic validator merges them), so the new call also removes a deprecation warning.

**Ceiling**: 4 terms × (3 + 5×2) pages = 52, plus "chef de produit" France 2 = **54 listing requests**.

## R3 — Descriptions only for unknown jobs (the library gap)

**Decision (recommended, open point O1)**: a small adapter module `core/scrapers/boards/_linkedin_detail.py` that drives jobspy's own `_fetch_details(job_id)` for the unknown ids, so description and `description_md` stay byte-identical to what every stored row has today. Fall back to option B if a spike shows the internal state (`scraper_input`, `session`) cannot be built outside `scrape()`.

**Why a gap exists**: jobspy offers no "fetch these job ids" API. `fetch_description` makes one `GET /jobs/view/{id}` per result inside `_process_job`, unconditionally, with no pause. There is no hook to skip known ids.

**Alternatives**: B, own GET + parse (`show-more-less-html__markup`) with another HTML-to-markdown path: no private API but a divergent `description_md`; C, no descriptions: rejected (the extractor and scorer need them); D, patch jobspy in the image: rejected (diverging fork, deploy coupling).

**Risk and mitigation**: private function on a pinned version. Mitigations: `requirements.txt` keeps `python-jobspy==1.5.0`; a CI contract test fails if `_fetch_details` or the `description_fields` helper disappears; the adapter is the only importer.

### R3 spike result (T002, 2026-12-14; no network: sockets blocked, stub sessions only)

Run in a throwaway venv with `python-jobspy==1.5.0` (outside the repo; script and venv in the session scratchpad, never committed). Findings:

- **Callable**: `jobspy.linkedin.LinkedIn._fetch_details(self, job_id: str) -> dict[str, object]`. One `GET {base_url}/jobs/view/{job_id}` per call; no sleep, no retry, no timeout of its own.
- **State it needs outside `scrape()`**: `LinkedIn()` takes no arguments (`Scraper.__init__` sets `log`, `error`, `warnings`). It then needs only `self.session` (any object with `.get(url)` returning `.status_code`, `.text`, `.url`) and `self.scraper_input` (a `ScraperInput`; only `description_format` and `country_indeed` are read). Both are plain attributes, so an adapter can build the real session exactly as `scrape()` does (`create_session(RequestsRotating(proxies, clear_cookies=True), scraper_input, linkedin.constant.headers)`) or inject a stub in tests. `scrape()` itself is not required.
- **Equivalence**: for the same page, the adapter-style call returned `description`, `emails`, `job_type`, `job_level`, `job_function`, `company_industry`, `company_logo` **identical** to the values a full `scrape(fetch_description=True)` stores (all seven compared equal). Description is Markdown by default (`description_format=MARKDOWN`), so it feeds `description_md` exactly as today.
- **Request counts verified**: full scrape of 1 listing page with 2 cards = 3 GETs (1 listing + 1 per card); the adapter path = 1 GET per unknown id and none for the listing.
- **Refusal signals**: on a 429 or 403 `_fetch_details` **returns `{}`** and appends `"job <id>: response status code 429 (blocked: use a proxy)"` to `self.warnings` (no exception, `self.error` stays None). A redirect to a non-job path (auth wall) also returns `{}` with a warning `"redirected to /authwall"`. Listing: a 429 sets `self.error` ("response status code 429 (blocked: use a proxy)") and returns no posts; a 200 page without cards and not the known empty page sets `"unexpected page with no jobs (blocked?)"`.
- **Consequence for the adapter**: matching the status code from the warning *text* is brittle. The adapter should wrap the session it injects and record the last response status itself (so 403/429 vs redirect vs other is decided from the status, not a message), and treat `{}` plus a recorded 403/429 as a refusal, `{}` plus a redirect or 200-without-markup as a failed fetch (O4: drop the posting, retry tomorrow).
- **Private surface to guard (T018)**: `LinkedIn._fetch_details` and its signature, the `session`/`scraper_input` attributes, `jobspy.util.create_session`, `RequestsRotating`, `jobspy.linkedin.constant.headers`; plus `requirements.txt` pinning `python-jobspy==1.5.0`.

**Spike verdict: GO on adapter A** (decided by the PO on 2026-12-14, with the status-recording session wrapper, the 1.5.0 pin and the T018 signature guard). Fallback B (own parser) is not needed.

## R4 — Where schedule and cooldown live

**Decision**: three keys in `config`: `scraper.linkedin.last_run_date` (UTC `YYYY-MM-DD`), `scraper.linkedin.cooldown` (`pending` or absent), `scraper.linkedin.last_outcome` (one human-readable line). Written only by `JobStorage.record_source_run`, called by the API `source_run` event handler (API path) and directly (direct path). Read through `JobStorage.get_source_schedule`, exposed in the plan as `source_schedule`.

**Why config and not a table**: no schema change (Principle XI expand/contract not triggered), same family as the existing `scraper.<slug>.enabled` and `.disabled_reason` keys that the `source_disabled` event already writes, visible in the run report and in one SQL line for diagnosis. **Date source**: the writer's clock (the API process, UTC), not the client's, so the cron container's timezone or drift cannot shift the day.

**Alternatives**: a new `source_runs` table (clean history, but a migration and a heavier contract for three values); keeping state in a file on the agent container (not shared with the API path, lost on rebuild); deciding the day on the client from `runs` (a `runs` row exists only for completed runs, which is the failure case we care about).

## R5 — Skipping: switch vs schedule

**Decision**: the manual switch (`enabled_sources`) and the automatic schedule (`source_schedule`) stay separate. `enabled_sources` keeps its current meaning, so `test_plan_field_for_field` and the identity tests keep proving "plan equals the direct config read".

**Alternative rejected**: folding the schedule into `enabled_sources` (loses the reason in the report and breaks the field-for-field contract).

## R6 — Known-URL list: content, bound, form

**Decision**: `known_urls` is `{"linkedin": [canonical URL, …]}`: `jobs.canonical_url` where `source='LinkedIn'`, `last_seen` within 14 days (the scraper asks for 10; 4 days of margin), `description` non-empty, newest first, hard cap 5,000.

**Evidence (prod, read-only, 2026-12-14)**: 755 LinkedIn rows in total, all with a description; 142 seen in the last 14 days; `url` and `canonical_url` are already the form `https://www.linkedin.com/jobs/view/<id>`. The list is therefore a few hundred entries at most today (about 45 bytes each), well under any response limit.

**Matching in the scraper**: extract the numeric id with a local regex `/jobs/view/(\d+)` from both the known list and each listing URL (the scraper cannot import `core.storage.normalize_url`: purity guard), compare ids. This recognises a job whatever the URL spelling or country subdomain.

**Why "non-empty description" matters**: `_upsert_job_raw`'s `ON CONFLICT … DO UPDATE SET` does not include `description`/`description_md`, so a job first stored without a description would never get one. The list excludes such rows so they are fetched again, and the scraper does not submit a posting whose description fetch failed (O4).

## R7 — Pacing

**Decision**: injected `sleep` and `rng` on the scraper (`random.uniform(8, 20)` between searches, `random.uniform(2, 5)` between description fetches); the old fixed `time.sleep(4)` and `time.sleep(2)` go. jobspy's internal 3–7 s between listing pages stays (it is inside the ceiling and is already randomised). Tests record the requested sleeps instead of sleeping.

## R8 — Duration estimate (not a requirement)

Steady run: 25 searches × ~14 s average pause ≈ 350 s, plus ~54 listing requests and 29 inter-page sleeps of ~5 s ≈ 230 s, plus a few dozen details × ~3.5 s ≈ 2 min, so about 10–12 minutes. Catch-up (150 details) adds about 9 minutes. The pipeline's broad scrape already took 25 minutes per run in the 07:00/11:00/16:00 logs with LinkedIn failing fast, so one LinkedIn run of this size is acceptable.

## R9 — The "float" error

**Decision**: wrap each search so that an unexpected exception prints term, country, exception type and `traceback.format_exc()`, then continues. No behavioural fix. Observation for the CTO: `dataframe_to_postings` already guards NaN descriptions and dates; with listing-only calls the description column is empty at conversion time, so the error may change shape or vanish. The traceback is the point.

## R10 — Staging and verification without touching LinkedIn

**Decision**: staging runs with `scraper.linkedin.enabled=false`; behaviour is proven by stubbed tests and the direct-vs-API identity test. The only real-LinkedIn exercise is the PO-triggered first production run after release. Reason: verva's address is the blocked one, and staging runs from the same host.

## R11 — Root-cause timeline: LinkedIn and the jobspy upgrade (2026-12-14 investigation)

**Decision**: replace "stop on first refusal" by a bounded retry (plan O11) and keep jobspy pinned to 1.5.0.

**Timeline (UTC, from image layers, deploy pulls and the agent log; read-only)**:

- jobspy in prod images: **1.1.82** for builds of 10-12 to 10-15, **1.3.0** for 10-17 to 12-04 15:33, **1.5.0 from the 12-04 21:22 rebuild** onward (21:22, 21:24, 12-05, 12-06, 12-07, 12-13 builds). 1.5.0 was released on PyPI on 2026-11-20.
- Mechanism: `requirements.txt` carried a loose `python-jobspy>=0.1.0` until `305048a` (12-14, pinned to 1.5.0). The 12-04 21:21/21:24 pulls (release A) changed the fastapi pin, which invalidated the pip layer, so the rebuild silently took the newest jobspy: **1.3.0 → 1.5.0 via the unpinned requirement**.
- LinkedIn new jobs: ~1,700/day on good days around 1–16 Nov, degraded and intermittent from ~17 Nov (partial recoveries), 13–212/day late Nov to 12-04, then **0–5/day from 12-05 onward** with "blocked: use a proxy" hints (the 1.5.0 message text). DB `first_seen`: 58 on 12-03, 0 on 12-04 to 12-07, 7 on 12-08, 1 on 12-09, none after.
- Not causes: no LinkedIn scraper file changed in the window; `_jobspy_helpers.py` changes (NaN guard, description_md) shipped with 050 on 12-13, after the collapse; `ingestion_scope` is unchanged since the first backup (12-06; earlier history unrecoverable).
- Not the whole story: 429s and the "float" error already appeared on bad days in early and mid November under 1.3.0, so intermittent throttling predates 1.5.0. The upgrade turned an intermittent failure into a permanent one; it did not create it.

**Library difference (wheels diffed, never executed outside the A/B)**: 1.1.82 builds a `requests` session with urllib3 `Retry(total=3, status_forcelist incl. 429, backoff_factor=5)` (waits 5, 10, 20 s), timeouts 10 s/5 s and extra headers. **1.3.0 → 1.5.0 has no retry and no timeouts**; wire behaviour is otherwise nearly identical (same headers, 3–7 s between pages, cookies cleared). 1.5.0 never raises on a refusal: listing refusals go to `df.attrs["errors"]`, description refusals to `df.attrs["warnings"]`. So the retry-on-429 behaviour was already gone with 1.3.0, not only 1.5.0.

**A/B from verva (same address, "product manager", 15 results, hours_old=240, descriptions on, throwaway venvs, alternating versions 4–6 min apart; 3 of 4 planned searches ran)**:

| Search | Rows | Descriptions | 200 / 429 | Time |
|---|---|---|---|---|
| 1.1.82 Switzerland | 15 | 15 | 17 / 21 | 111 s |
| 1.5.0 Switzerland | 10 | 4 | 5 / 7 (listing error "blocked: use a proxy", 6 description warnings) | 9 s |
| 1.1.82 France | 15 | 15 | 17 / 21 | 100 s |
| 1.5.0 France | not run (workstation slept; the PO declined a rerun) | | | |

Reading: the address is throttled, not hard-blocked; 1.1.82's retry with backoff rode through 21 refusals, 1.5.0 failed within 9 s. n=1 per cell, 1.3.0 (the version that actually ran until 12-04) was not tested; the evidence is directional, not a measured effect.

**Rationale for the O11 rule**: a single refused request is often transient under throttling (the A/B shows recovery within seconds-to-tens-of-seconds), so one repeat after 20–40 s recovers most of it, while a second consecutive refusal is the real block signal and still ends the run at a cost of two refused requests.

**Alternatives considered**: pin back to 1.1.82 (needs `numpy==1.26.3` and `tls-client`, older private API, rejected by the PO); keep stop-on-first (rejected: would have aborted the runs that 1.1.82 completed); rely on a proxy (out of scope, excluded by the PO).

## R12 — Baseline (T001)

Branch `051-linkedin-polite-scraping`, rebased on `main` at `e1f26cf` (contains the 050 `description_md` fix `b983abe` and the health-threshold change). `ruff check .` clean; `python -m pytest tests/`: 976 passed.
