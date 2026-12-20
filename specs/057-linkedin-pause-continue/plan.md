# Implementation Plan: LinkedIn pause and continue (spec 057)

**Branch**: `057-linkedin-pause-continue` (worktree `/Users/jeanclaudevd/AI-Suite/job_agent-057`, from `main` at `2729563`) | **Date**: 2026-12-20 | **Spec**: `specs/057-linkedin-pause-continue/spec.md`
**Supersedes (only)**: spec 051's refusal handling, pacing and one-run cooldown. 051's curated 25 searches, once-a-day gate, known-URL skip, "no description, no submit" (O4) and API-path parity stay.

## Summary

Make the LinkedIn scraper behave like the simulation that worked (23 min, 25/25 descriptions, each 429 cleared on its first retry): one listing page per call, long random pauses, a 60-120 s wait then the **same** request again on a refusal (3 retries per request, 8 refusals per run), no cooldown skip, a 60-description budget, and a run report that says what happened. Scope: `core/scrapers/boards/linkedin.py`, the cooldown and report-line code in `core/storage.py`, the two scheduler blocks and the event builder in `core/scrape.py`, `SourceRunEvent` in `api/schemas.py`, and one timeout in `core/tasks.py`. No other source, no scorer, no front.

**Assumed defaults for the open points (the PO left them blank; confirm at review)**: (1) 3 retries per request and 8 refusals per run; (2) description budget 60, plus a 55-minute wall-clock guard on description fetches; (3) one staging probe with LinkedIn on, limited to 3 searches and 5 descriptions through `LINKEDIN_PROBE=1`, only on the PO's explicit go.

## Technical Context

**Language/Version**: Python 3.11. **Dependencies**: none new; `python-jobspy==1.5.0` stays pinned (`requirements.txt:10`).
**Storage**: SQLite via `JobStorage` only; no schema change (the new report fields travel in the existing event and the existing detail line; config keys unchanged).
**Testing**: `ruff check .`, `python -m pytest tests/` (no network anywhere), OpenAPI snapshot, `web` types regenerated; staging probe for the one real-LinkedIn check.
**Target**: verva (Docker Compose), nightly cron 16:30 UTC; INGEST_VIA_API on in prod, so the API path and the direct path both keep working and produce the same report.
**Constraints**: LinkedIn time up to 60 min in a run (FR-008); no proxy; the scraper stays a pure function (known URLs from the plan; no DB or config access).
**Unknowns**: none left. jobspy `offset` verified in `research.md` R1; every lock and timeout checked in R7.

## Grounding in the real code

- `core/scrapers/boards/linkedin.py` (240 lines): constants at 46-52 (`SEARCH_PAUSE (8,20)`, `DETAIL_PAUSE (2,5)`, `RETRY_PAUSE (20,40)`, `MAX_RETRIES_PER_RUN 3`, `MAX_DESCRIPTIONS_PER_RUN 150`, `LISTING_TIMEOUT_SECONDS 90`); `_with_retry` 90-110; `fetch` 114-148; `_search` 153-190 (`results_wanted = 25 if Switzerland else 15`); `_describe_unknown` 198-232; `_stop` 192-196.
- `core/scrapers/boards/_linkedin_detail.py`: `JobspyDetailFetcher` (one GET per call, `REQUEST_TIMEOUT_SECONDS = 20`): unchanged.
- `core/storage.py:4974-5046`: `SCHEDULED_SOURCES`, `SOURCE_RUN_OUTCOMES`, `source_run_detail`, `get_source_schedule` (the `cooling_down` branch), `record_source_run` (sets/clears `cooldown`).
- `core/scrape.py:100-127`: `_SKIP_TEXT`, `_announce_skip`, `_source_run_event`; direct path 596-616; API path 815-826.
- `api/schemas.py:395-407`: `SourceRunEvent`; `api/routers/ingest.py:118-122` persists it through `record_source_run`.
- `core/tasks.py:27-35`: `TASK_TIMEOUTS`; `core/tasks.py:49`: `CRON_LOCK_WAIT_SECONDS`.
- Tests already in place from 051 to extend: `tests/test_linkedin_polite.py`, `tests/test_linkedin_request_budget.py`, `tests/test_linkedin_orchestration.py`, `tests/test_ingest_linkedin_state.py`, `tests/test_linkedin_detail_contract.py`, `tests/_linkedin_fakes.py`.

## Constitution Check (v2.1.3)

- **I. Filet large, point de filtrage unique: PASS.** The LinkedIn search list stays a static curated list in code (051 FR-007); `offset=10` is a paging parameter, not a scope. The PM-first ordering of the description budget uses a static module pattern, never `job_filter.titles` or a profile (R5); it orders a scarce fetch, it prunes nothing (every posting stays eligible next run). Flagged to the CTO.
- **VIII. Scrapers pure: PASS.** No DB or config read in the scraper; `known_urls` still come from the plan/`_scraper_kwargs`; sleep and rng are injected; the only new ambient input is `LINKEDIN_PROBE` (process env, default off, tests inject it).
- **X. Catalogue partagé / espace utilisateur: PASS.** State is platform-level config (the once-a-day `last_run_date`); the cooldown key is removed from the logic, not migrated; nothing user-keyed.
- **XI. Migration progressive: PASS.** Additive event fields with defaults (an old client's event still validates); `skipped_cooldown` stays in the enum, never emitted; stale `cooldown=pending` values are ignored, so the upgrade needs no prod write; both ingest paths change in step.
- **VII. Sécurité d'abord: PASS.** No new secret or credential; no LinkedIn login (non-goal); no new endpoint.
- **IV / II / III / V / VI / IX.** No LLM in this path (IV, IX); no improvement path (II); no user seam change (III); surgical edits to named files only (V); empirical validation via the simulation already run plus the staging probe (VI).
- **Files on the CLAUDE.md "never modify" list touched because the spec concerns them**: `core/scrape.py` (scheduler blocks and event builder only), `core/storage.py` (the cooldown branch and the detail line only), `core/scrapers/boards/linkedin.py` (the scraper itself). `core/tasks.py` is not on the list.

**Gate result: PASS, no unjustified violation; Complexity Tracking is empty.** Post-design re-check: unchanged.

## Design (decisions in research.md; entities in data-model.md; contract in contracts/)

1. **Pacing and paging** (R1, R4): `SEARCH_PAUSE (35,55)`, `DETAIL_PAUSE (15,30)`, `RETRY_PAUSE (60,120)`; `LINKEDIN_SEARCHES` = 25 curated `(term, country, 0)` + 4 `(term, "Switzerland", 10)` placed after their page-1 search = 29 calls; `results_wanted=10`; pass `offset` to `scrape_with_timeout`.
2. **Retry** (R2): `_with_retry` loops up to 3 repeats of the identical `attempt()`, each after `RETRY_PAUSE`; a run-wide `refusals` counter stops at 8; a timeout stops at once. Counters feed the report. The stop keeps what exists: known postings (refresh `last_seen`) and unknown ones that already have a description are submitted (US3).
3. **No cooldown** (R3): remove the `cooling_down` branch and the key write; keep `last_run_date`; `completed` also deletes a stale `cooldown` key; the two `cooling_down` blocks in `core/scrape.py` become dead and are removed with their `_SKIP_TEXT` entry.
4. **Budget** (R5): 60 descriptions, static PM pattern first, `descriptions_capped`, 55-minute guard.
5. **Report** (R8): five additive fields in `run_report`, `_source_run_event`, `source_run_detail`, `SourceRunEvent`.
6. **Timeout** (R7 item 3): `TASK_TIMEOUTS["scrape"]` 3600 to 7200.
7. **Probe** (R9): `LINKEDIN_PROBE=1`.

## Test strategy (tests first; no network anywhere)

Red-by-design tests are ticked in `tasks.md` but committed with the task that turns them green.
- **Retry** (SC-004): 429 then 200 on a search, and on a description: run completes, 2 refusals, 2 retries, pause recorded in `RETRY_PAUSE`; 3 retries then success; 4th consecutive refusal on one request stops (`stopped_429`); 8 refusals across different requests stop on the 8th; a timeout stops at once with no repeat.
- **Pacing**: injected `sleep`/`rng` records every pause: all in range, not constant, none before the first search or the first description; `pause_seconds` equals the sum.
- **One page per call**: stubbed `scrape_with_timeout` asserts `results_wanted=10` for all 29 calls and `offset=10` on exactly the 4 Switzerland page-2 calls, each directly after its page-1 call; the search list de-duplicates on `(term, country, offset)`.
- **Budget**: 100 unknown postings with a mix of PM and other titles, budget 60: 60 fetched, PM first, `descriptions_capped = 40`, `cap_hit` true; wall-clock guard with a fake clock stops new fetches at 55 min and counts the rest.
- **No cooldown**: `stopped_429` then the next day's `get_source_schedule` says run; a stale `cooldown=pending` is ignored; `completed` removes it; nothing emits `skipped_cooldown`.
- **Report**: `_source_run_event` and `source_run_detail` carry the five fields and the format is pinned (the one-line summary string); `SourceRunEvent` accepts old bodies without them and new ones with them; direct vs API path produce the same detail line (the 051 identity test extended).
- **Request budget** (`test_linkedin_request_budget.py`): worst case = 29 listing calls + 60 descriptions + 3 retries x 8 refusals bounded; the old 051 numbers are replaced.
- **FR-008 guards**: `TASK_TIMEOUTS["scrape"] >= LINKEDIN_BUDGET_SECONDS + 3600`; no HTTP call inside the LinkedIn waits (scraper is pure); the `LINKEDIN_PROBE` slice is exactly 3 searches and 5 descriptions and is off by default.
- **jobspy guard**: `inspect.signature(jobspy.scrape_jobs)` has `offset` and `results_wanted` (R6).
- **OpenAPI**: snapshot and `web` generated types regenerated for the additive `SourceRunEvent` fields; `npm run check:api` shows no drift.

## Evals gate and release

- **Order**: spec and plan committed, then this `tasks.md`, then STOP for the **CTO review** (retry semantics, the PM-pattern risk, the timeout change, the removal of the cooldown) and the **evals gate** (API contract touched, scraper behaviour, scheduler); only then `/speckit-implement`.
- **Release** (full process): branch, `ruff` + `pytest` green, CI green on both workflows for the exact SHA (the web workflow runs because the OpenAPI types change), staging on that exact SHA from the newest prod backup. Staging normally runs with LinkedIn **off**; the probe (LinkedIn on, `LINKEDIN_PROBE=1`, 3 searches and 5 descriptions) needs the PO's explicit go, and LinkedIn is switched off again afterwards. Then ff-only merge, the PO pushes `main`, deploy only on the PO's explicit deploy go (merge approval is not the deploy go), then the SHA and tailscale checks.
- **Watch** (SC-001 to SC-003): 7 daily runs: runs completing all 29 searches, new LinkedIn jobs per day, refusal rate, duration. Agents report; the PO decides slower pacing versus fewer searches above 20% refusals. LinkedIn stays under the PO's own switch; no agent flips it, and `scripts/scraper_toggle.py all-on` is never used.
- **No prod writes by agents** at any step; the stale cooldown key needs none (ignored).

## Project Structure

### Documentation (this feature)
```
specs/057-linkedin-pause-continue/
├── spec.md · plan.md · research.md · data-model.md · quickstart.md · tasks.md
├── contracts/source_run_event.md
└── reviews/ (cto.md, evals.md)
```

### Source code (expected touch points; the exact list is for `/speckit-tasks`)
```
core/scrapers/boards/linkedin.py        constants, search tuples, _with_retry, _search, _describe_unknown, report, probe
core/storage.py                         get_source_schedule (drop cooling_down), record_source_run, source_run_detail
core/scrape.py                          drop the two cooling_down blocks, _source_run_event fields
core/tasks.py                           TASK_TIMEOUTS["scrape"] = 7200
api/schemas.py                          SourceRunEvent additive fields; api/openapi.json and web types regenerated
tests/                                  extend the five LinkedIn tests, tests/test_worker_*.py timeout guard
docs/                                   docs/infrastructure.md (LinkedIn pacing, the 7200 s task timeout), migration-checklist entry
```

## Risks and open points for the CTO

- **R-1 Burst limits are per burst, not per day** (spec assumption, supported by one simulation of 39 requests). SC-001/SC-002 are the real test; mitigation is the 7-day watch and a documented knob (the pause constants).
- **R-2 Retry hammering**: 3 retries x up to 8 refusals is at most 32 extra requests, each after 60-120 s; a stop costs only that day.
- **R-3 PM-first ordering uses a static pattern**: it orders, never prunes; reviewer to confirm it does not breach the "never derive from titles" rule. Fallback: listing order only (drop the ordering), at the cost of fetching non-PM postings first.
- **R-4 Run length**: nominal 45 min, worst case about 72 min without the 55-min guard; with the guard the description phase ends by minute 55. The pipeline (other sources, scoring) follows after LinkedIn; the whole cron run is about 90 min.
- **R-5 `TASK_TIMEOUTS["scrape"]` 7200** lets a stuck manual scrape hold the pipeline lock for 2 h before being killed. Alternative: exclude LinkedIn from the worker's manual scrape. Recommendation: raise to 7200 (smaller change, same gate).
- **R-6 Probe flag in production code**: `LINKEDIN_PROBE` is read at construction, off by default, never in compose. Alternative: a constructor argument set only by a staging script (no env read). Recommendation: constructor argument plus a one-line staging runner, decided at tasks time.
- **R-7 Local jobspy 1.1.82 in the Mac venv** differs from the pinned 1.5.0 (offset rounding); tests stub the library and one signature guard covers the contract.

## Complexity Tracking

Empty: no violation to justify.
