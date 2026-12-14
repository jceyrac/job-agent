# Feature Specification: LinkedIn polite scraping

**Feature Branch**: `051-linkedin-polite-scraping`

**Created**: 2026-12-14

**Status**: Draft. PO decisions of 2026-12-14 folded in; assumptions A1, A2, A5 and requirement FR-012 accepted, A8 changed ("chef de produit" added for France only). Ready for `/speckit-plan`.

**Scope**: the LinkedIn source only: how often it runs, what it searches, how fast it asks, what it fetches, and what it does when LinkedIn says stop. Touches the LinkedIn scraper, the scrape orchestration (both ingest paths) and the ingest plan (one additive field). No change to other sources, the ingestion scope, scoring or the tracker.

**Input**: Jean Claude, 2026-12-14, after the LinkedIn incident (read-only diagnosis in the same session): "Pause LinkedIn now, then a spec: stop on the first 429 with a one-run cooldown, randomised pauses, LinkedIn once a day, a static LinkedIn-only list of 4 terms and 6 countries, descriptions only for jobs not already in the DB, known URLs injected through the ingest plan, deduplicated terms, traceback logging for the float error. Success: no 429 in a normal run, LinkedIn new jobs back to a steady daily count."

**Release**: full process (this touches the API ingest plan): branch → staging on the exact SHA → CI green on that SHA → `git merge --ff-only` onto `main` → `scripts/deploy.sh` → SHA check. The evals gate runs before `/speckit-implement` (API/schema change).

## Clarifications

### Session 2026-12-14 (PO decision after the release-timeline investigation)

- **Changed**: FR-004. The literal "stop on the first 429" becomes a bounded retry: one repeat after a random 20–40 s wait, stop for the run on a second consecutive refusal, then the one-day cooldown as before. jobspy stays pinned to 1.5.0. Plan O11, research R11.

### Session 2026-12-14 (PO review of the draft)

- **Accepted as written**: A1 (LinkedIn runs in the first pipeline run of the UTC day), A2 (a 429 skips the next daily LinkedIn run), A5 (cap of 150 description fetches per run), FR-012 (same behaviour on the API path and the direct path).
- **Changed**: A8. "chef de produit" is added as a LinkedIn term for **France only** (not Switzerland, not any other country). "responsable produit" stays out. The curated LinkedIn list is therefore 4 English terms × 6 countries plus one French term × France = **25 searches** per run.

## Context

**What happened (measured, 2026-12-14).**
- Since about 3 December 2026 LinkedIn refuses requests from the production server's address (HTTP 429, "blocked: use a proxy"). The latest full run (13 December, 16:00 UTC) returned **0 jobs from 80 searches**. New LinkedIn jobs per day in the database: 20 to 60 in late November, 58 on 3 December, then 7, 1, and none after 9 December.
- Each run does 10 terms (one listed twice) × 8 countries = **80 searches**. Per search it requests 2 or 3 listing pages and then **one description page per result with no pause**. That is up to 170 listing pages plus 1,300 description pages: **up to 1,470 requests per run**, and the pipeline runs **3 times a day** (07:00, 11:00, 16:00 UTC): **up to about 4,410 requests per day**.
- Roughly **95% of those description requests are wasted**: the search window is 10 days and the pipeline runs 3 times a day, so a given job is returned by about 30 consecutive runs. Only about 1 in 30 is new to the database.
- Probes from the server on 14 December: some listing requests are refused at once, and about 40% of description requests are refused. The block is partial and per address, so it can ease if the volume drops, but that is not guaranteed.
- In production, **51 of 80 searches per run** end with the error "expected string or bytes-like object, got 'float'", which throws away that whole search. The cause has not been reproduced (synthetic rows and the real code on partial data both ran clean).
- **Interim measure in force:** LinkedIn is switched off on production (`scraper.linkedin.enabled=false`, PO decision). It stays off until this spec is released and Jean Claude switches it back on.

**Design stance (PO).** Be a polite client: ask for far less, ask slowly and unpredictably, once a day, and stop at the second consecutive refusal (one repeat after 20–40 s). Do not try to get around the block (no proxy, no rotating address).

## User Scenarios & Testing *(mandatory)*

### User Story 1 — A normal LinkedIn run is small and slow (Priority: P1)

LinkedIn runs once a day, queries only a short curated list (4 terms × 6 countries, plus "chef de produit" for France only = 25 searches), pauses a random 8 to 20 seconds between searches and 2 to 5 seconds between description fetches, and never asks twice for the same thing.

**Why this priority**: it removes the cause of the incident (about 4,410 requests a day) and is what lets LinkedIn work again.

**Independent Test**: run the LinkedIn source once against a recorded or stubbed LinkedIn; count requests, search pairs and pauses from the run log.

**Acceptance Scenarios**:

1. **Given** the scraper is enabled, **When** it runs, **Then** it performs exactly 25 searches: the terms product manager, product owner, head of product, product lead, each in Switzerland, France, United Kingdom, Netherlands, Germany, Austria, plus "chef de produit" in France only, with no pair repeated.
2. **Given** a run, **When** it moves from one search to the next, **Then** it waits a random time between 8 and 20 seconds, and between two description fetches a random time between 2 and 5 seconds (the waits are not constant).
3. **Given** the ingestion scope lists other terms (for example "responsable produit") or other countries (for example Russia, Türkiye), or a curated term outside its country ("chef de produit" in Switzerland), **When** LinkedIn runs, **Then** none of them is queried on LinkedIn; the scope is unchanged for every other source.
4. **Given** the platform's pipeline runs three times in one UTC day, **When** the second and third runs start, **Then** LinkedIn is skipped in them and the run report says why.

---

### User Story 2 — LinkedIn says stop, we stop (Priority: P1)

On the first 429 from LinkedIn the scraper stops for the whole run (no further LinkedIn request), keeps what it already collected, and the next scheduled LinkedIn run is skipped (one-run cooldown). The cooldown survives restarts and is visible in the run report.

**Why this priority**: today one refusal is followed by more than a thousand further requests. Stopping at the first one is what keeps a soft limit from becoming a long block.

**Independent Test**: stub LinkedIn to answer 429 at a chosen request; assert no request after it, a recorded cooldown, and a skipped next run.

**Acceptance Scenarios**:

1. **Given** the 9th search of a run gets a 429, **When** it happens, **Then** no further LinkedIn request is made in that run, the 8 earlier searches' jobs are kept and saved, and the run report states "LinkedIn stopped: 429 at search 9".
2. **Given** a 429 stopped the previous LinkedIn run, **When** the next scheduled LinkedIn run comes, **Then** it is skipped with "LinkedIn cooling down after a 429 on <date>", and the run after that behaves normally.
3. **Given** a cooldown is recorded, **When** the application restarts or the pipeline runs in a fresh process, **Then** the cooldown still applies.
4. **Given** a 429 on a description fetch (not on a search), **When** it happens, **Then** the same rule applies (one repeat after 20–40 s, stop and cool down on a second consecutive refusal).
5. **Given** a run finishes without any 429, **When** it ends, **Then** no cooldown is set.

---

### User Story 3 — Descriptions only for jobs we do not already have (Priority: P1)

The scraper fetches a job's description page only if its URL is not already in the database. The list of known LinkedIn URLs reaches the scraper through the ingest plan, so the scraper itself never reads the database.

**Why this priority**: about 95% of today's requests are descriptions of jobs we already hold; this is the largest single saving.

**Independent Test**: give the scraper a plan containing known URLs and a listing that returns a mix of known and unknown; assert description fetches happen only for the unknown ones.

**Acceptance Scenarios**:

1. **Given** a search returns 15 jobs of which 12 URLs are in the plan's known list, **When** the scraper processes it, **Then** it fetches 3 description pages and the 12 known jobs are not re-fetched.
2. **Given** a known job is returned again, **When** the results are saved, **Then** the existing job is not duplicated and not overwritten with an empty description.
3. **Given** the plan is built the same way on the direct path and on the API path, **When** both are compared, **Then** the known-URL list is identical (the same parity rule as the other plan fields).
4. **Given** the known-URL list is empty or missing (older plan), **When** the scraper runs, **Then** it behaves as if no job is known (fetches all descriptions) and does not fail.

---

### User Story 4 — A failure leaves a trace (Priority: P2)

When a LinkedIn search fails with an unexpected error (such as the "float" error), the run log records the full traceback and the search identity (term, country), so the cause can be found. No speculative fix is part of this spec.

**Why this priority**: 51 of 80 searches per run die on an error nobody has been able to reproduce; the information to reproduce it is not in the log.

**Independent Test**: force an exception inside a search; assert the log has the term, the country and a traceback, and that the run continues with the next search (unless it is a 429).

**Acceptance Scenarios**:

1. **Given** an unexpected exception in one search, **When** it is caught, **Then** the log contains the term, the country, the exception type and the full traceback, and the run goes on to the next search.
2. **Given** a 429, **When** it is caught, **Then** it is handled as in User Story 2 and not logged as an unexpected error.

### Edge Cases

- **First run after the pause.** The database has no LinkedIn job since 9 December, so the first run will find many unknown jobs and fetch their descriptions: the one catch-up run is larger than a steady-state run (bounded, see FR-009).
- **LinkedIn still blocks the address when the switch is turned back on.** A refusal is repeated once after 20–40 s; a second consecutive refusal stops the run and starts the cooldown; the cost is a handful of requests, not a thousand.
- **The cooldown date falls on a day the run does not happen** (e.g. the scheduler is down): the cooldown applies to the next scheduled LinkedIn run whenever that is, then clears.
- **A 429 on the very first request.** Zero jobs, cooldown set, the run report says so.
- **A job is returned by two searches in the same run.** Fetched and saved once.
- **LinkedIn returns fewer results than asked.** Fewer description fetches; nothing is retried to make up the number.
- **The switch is off** (`scraper.linkedin.enabled=false`): LinkedIn is skipped exactly as today and no cooldown or last-run state changes.
- **Time zone.** "A day" is a UTC day.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001 Static LinkedIn list.** LinkedIn queries a fixed, curated, LinkedIn-only list: 4 terms (product manager, product owner, head of product, product lead) each searched in 6 countries (Switzerland, France, United Kingdom, Netherlands, Germany, Austria), plus the term "chef de produit" searched in France only (PO, 2026-12-14). That is 25 (term, country) pairs. The list is defined with the LinkedIn source and is **never** derived from the ingestion scope (`title_families`, `search_locations`), from a profile, or from any fit judgement (Constitution I, CLAUDE.md scraper rule). Russia and Türkiye remain in the platform scope for the sources that use them.
- **FR-002 No duplicate searches.** The curated pairs are deduplicated before use (case-insensitive); a (term, country) pair is searched at most once per run.
- **FR-003 Pauses.** Between two searches the scraper waits a random duration uniformly between 8 and 20 seconds; between two description fetches, between 2 and 5 seconds. The waits are randomised, not fixed.
- **FR-004 Bounded retry, then stop.** On an HTTP 429 (or the equivalent "blocked" refusal) on any LinkedIn request, the scraper waits a random 20–40 s and repeats that request once. If the repeat is also refused (second consecutive refusal), the scraper makes no further LinkedIn request in that run, keeps the jobs already collected, and reports the stop with the search where it happened. A success after a refusal clears the state. At most 3 retries are made per run; a refusal that would need a 4th retry stops the run. (Amended 2026-12-14, PO: replaces "stop on the first 429, never retried"; see plan O11.)
- **FR-005 One-run cooldown.** After a run stopped by a 429, the next scheduled LinkedIn run is skipped; the run after that is normal. The cooldown is stored on the platform side (not in the scraper), survives restarts, and appears in the run report and the plan. It is set only by a 429, cleared after the skipped run.
- **FR-006 Once a day.** LinkedIn runs at most once per UTC day: in the first pipeline run of the day. In the other runs of that day it is skipped with a stated reason. The last-run date is stored on the platform side, survives restarts, and is updated only when LinkedIn actually ran (or was stopped by a 429).
- **FR-007 Descriptions only for unknown jobs.** The scraper fetches a job's description only if its URL is not in the plan's known-URL list for LinkedIn. Known jobs are still passed to the ingest as seen (the plan checks that the existing ingest rules refresh their last-seen date and never overwrite a stored description with an empty one) but cost no description request.
- **FR-008 Known URLs through the plan.** The known-URL list is delivered through the ingest plan as one additive field, so the scraper stays a pure function with no database access (Constitution VIII). The direct path and the API path build the same value (identity, as for the other plan fields). A plan without the field is valid and means "nothing known".
- **FR-009 Request ceiling.** A steady-state run issues at most 54 listing requests (4 terms × (3 pages for Switzerland + 2 pages for each of 5 other countries) = 52, plus 2 pages for "chef de produit" in France) plus one description request per unknown job plus at most 3 retries. To bound the one-off catch-up run, the number of description fetches per run is capped at 150 (assumption A5, accepted); jobs beyond the cap are picked up by the next daily run.
- **FR-010 Failure trace.** Any unexpected exception inside a LinkedIn search is logged with the term, the country and the full traceback, and the run continues with the next search. No change of behaviour is made for the "float" error itself in this spec.
- **FR-011 Run report.** The run report states for LinkedIn: ran / skipped (and why: switch off, already ran today, cooling down) / stopped by a 429 (where); searches done; jobs found; description fetches made; known jobs skipped.
- **FR-012 Both ingest paths (accepted by PO, 2026-12-14).** The behaviour above applies on the API ingest path (the production default, `ingest_via_api=on`) and on the direct path, so the flag can be flipped without changing LinkedIn's behaviour.
- **FR-013 Switch respected.** `scraper.linkedin.enabled=false` keeps LinkedIn off exactly as today; switching it back on is Jean Claude's decision after release. Nothing in this spec re-enables LinkedIn.
- **FR-014 Tests.** Behaviour is covered by tests with a stubbed LinkedIn (no network): list and dedupe, pause bounds, stop on 429 with kept jobs and no further request, cooldown set/skip/clear, once per UTC day, unknown-only descriptions, plan parity between the two paths, absent known-URL field, failure trace. Existing scraper-purity and parity guards stay green.

### Key Entities

- **LinkedIn run state** (platform side): date of the last LinkedIn run; cooldown marker (set by a 429, cleared after the skipped run).
- **Known LinkedIn URLs**: the set of LinkedIn job URLs already in the database, delivered in the ingest plan.
- **LinkedIn run report entry**: outcome (ran / skipped / stopped), reason, counts (searches, jobs, description fetches, known skipped).

## Non-goals

- No proxy, rotating address, header or fingerprint games: the answer to a block is to ask less, not to hide.
- No change to Indeed, HeadHunter or any other source; no change to the ingestion scope, scoring, the tracker or `web/`.
- No automatic re-enabling of LinkedIn and no automatic retry after a block.
- No speculative fix of the "float" error; only the information needed to find its cause.
- No new LinkedIn sources of data (company pages, profiles): the same search and description pages as today, fewer of them.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001 No refusals in a normal run.** Over the first 7 daily LinkedIn runs after Jean Claude switches it back on, the logs show no 429 (if the address is still blocked, the first run stops after a refusal and its one failed repeat and the cooldown works as specified instead).
- **SC-002 Steady daily intake.** In the 14 days after re-enabling, new LinkedIn jobs per day return to the November range (20 to 60 on active days) on at least 10 days, with no stretch of 3 consecutive zero days.
- **SC-003 Request ceiling.** A steady-state LinkedIn run issues at most 54 listing requests plus the description requests for unknown jobs (plus at most 3 retries), about 75 requests a day against up to 4,410 today (a reduction of more than 98%), verified from the run logs; the catch-up run issues at most 54 + 150.
- **SC-004 One run a day.** LinkedIn appears in exactly one of the day's pipeline runs.
- **SC-005 Stop works.** In a stubbed run, after a refusal and its one repeat both fail, zero further LinkedIn requests are made, a refusal followed by a successful repeat does not stop the run, and the cooldown skips exactly the next LinkedIn run.
- **SC-006 Diagnosability.** Any search-level failure in a real run leaves a log entry with term, country and traceback.
- **SC-007** `ruff check .` and `python -m pytest tests/` stay green; the existing guards (purity, parity, no-SQL-in-api, provider naming) pass unchanged.

## Assumptions

- **A1** (accepted) "Once a day" means the first pipeline run of the UTC day (the 07:00 UTC run today). The other two runs skip LinkedIn.
- **A2** (accepted) "One-run cooldown" with a once-a-day cadence means the next daily LinkedIn run is skipped, so after a 429 LinkedIn is silent for the rest of that day and the whole next day.
- **A3** The cooldown and last-run state live on the platform side (a config entry written through the API or the orchestrator's run event), never inside the scraper.
- **A4** Search window, results asked per search (25 for Switzerland, 15 elsewhere) and the 10-day freshness window stay as today; only the volume and pacing change.
- **A5** (accepted) The cap on description fetches per run is 150 (about 3 to 4 minutes at the 2 to 5 second pause plus the listing time), chosen to bound the catch-up run. 
- **A6** The known-URL list contains LinkedIn jobs seen within the freshness window plus their canonical form, so a job returned by search is recognised however the URL is written.
- **A7** `INGEST_VIA_API` stays on in production; the direct path keeps parity but is not the path being optimised.
- **A8** (changed by PO) Terms are matched case-insensitively. The four general terms are English; "chef de produit" is added for France only. "responsable produit" and the other French terms of the platform scope are not searched on LinkedIn. PO may revisit the list after a week of data.
