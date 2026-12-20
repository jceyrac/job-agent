# Tasks: LinkedIn pause and continue (spec 057)

**Input**: `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/source_run_event.md`, `quickstart.md`.
**Rules**: tests first. A task that is red by design is ticked but committed together with the task that makes it green. Commit at every green point (`ruff check .` and `python -m pytest tests/`; web changes also lint, typecheck, vitest, build); run `git branch --show-current` before each commit; explicit paths; trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Worktree `/Users/jeanclaudevd/AI-Suite/job_agent-057`; never touch the 048 checkout. **No prod writes by agents.** LinkedIn stays under the PO's switch (never `scripts/scraper_toggle.py all-on`). No network in tests.

Format: `- [ ] Txxx [P?] [US?] description with file path`. Stories: US1 retry (P1), US2 pacing and paging (P1), US3 real stop costs only that run (P2), US4 report (P1).

## Phase 1: Gate before code

- [X] T001 **STOP: CTO review** of `plan.md` (retry semantics 3 per request and 8 per run, cooldown removal, PM-first ordering rule R-3, `TASK_TIMEOUTS["scrape"]` 7200 R-5, probe design R-6); recorded in `specs/057-linkedin-pause-continue/reviews/cto.md`: APPROVED with C1-C5, folded into `plan.md` and below.
- [X] T002 **STOP: evals gate** (scraper behaviour, API contract additive change, scheduler): `reviews/evals.md`; fold conditions into `plan.md` and these tasks. The PO confirmed the three defaults on 2026-12-20 (3 retries per request and 8 refusals per run; budget 60 with the 55-minute guard; one probe, 3 searches and 5 descriptions, only on his go). Result: PASS with E1-E3 (`reviews/evals.md`).

## Phase 2: Foundational tests that pin the existing contract (green before and after)

- [X] T003 [P] Extend `tests/test_linkedin_detail_contract.py`: assert `jobspy.scrape_jobs` has `offset` and `results_wanted` parameters (signature inspection only; comment the 1.5.0 behaviour from research R1; must pass on both the local 1.1.82 and the pinned 1.5.0).
- [X] T004 [P] Add `tests/test_task_timeouts_linkedin.py` (RED): `TASK_TIMEOUTS["scrape"] >= LINKEDIN_BUDGET_SECONDS + 3600`, `scrape_monitored` unchanged, `CRON_LOCK_WAIT_SECONDS` unchanged (FR-008).

## Phase 3: User Story 1 - A 429 pauses the run, it does not end it (P1)

- [X] T005 [US1] Tests first in `tests/test_linkedin_polite.py` (RED): 429 then 200 on a search and on a description completes the run with 2 refusals, 2 retries and the pause in `(60,120)`; 3 retries then success; the 4th consecutive refusal on one request stops (`stopped_429`); 8 refusals across different requests stop on the 8th, including the edge case where the 8th arrives on a repeat (C4: `refusals` counts every refused response, `retries` counts repeats sent); 429 with a partial listing then 200 adds each posting once (C5); a timeout stops at once with no repeat; the retry repeats the identical call arguments; a stopped run still returns known postings and described unknown ones (O4 intact).
- [X] T006 [US1] Implement in `core/scrapers/boards/linkedin.py`: `RETRY_PAUSE=(60,120)`, `MAX_RETRIES_PER_REQUEST=3`, `MAX_REFUSALS_PER_RUN=8`, rewrite `_with_retry` (loop of repeats, run-wide refusal counter, counters `requests`/`refusals`/`retries`), add only the final result of a search to the listing (C5), keep the timeout rule; grep that nothing else imports `MAX_RETRIES_PER_RUN` (it disappears). Makes T005 green.

## Phase 4: User Story 2 - Slow, even pacing with no bursts (P1)

- [X] T007 [US2] Tests first (RED) in `tests/test_linkedin_polite.py` and `tests/test_linkedin_request_budget.py`: recorded pauses lie in `(35,55)` before each search after the first and `(15,30)` before each description after the first, none before the first of each, not constant, `pause_seconds` equals their sum plus retry pauses; every search call passes `results_wanted=10`; `offset=10` on exactly the 4 Switzerland page-2 calls, each directly after its page-1 call; 29 calls; search list de-duplicates on `(term, country, offset)`; worst-case request budget = 29 listing + 60 descriptions + at most 8 refusal retries.
- [X] T008 [US2] Implement: `SEARCH_PAUSE=(35,55)`, `DETAIL_PAUSE=(15,30)`, `RESULTS_PER_CALL=10`, `LINKEDIN_SEARCHES` as `(term, country, offset)` with the four Switzerland page-2 entries, `_search` passes `offset`, `pause_seconds` accounting. Makes T007 green.
- [X] T009 [US2] Tests first (RED) in `tests/test_linkedin_polite.py`: description budget 60 with unknown postings taken in listing order (C1: no title pattern and no title ordering anywhere), `descriptions_capped` and `cap_hit`; the wall-clock guard with a fake clock stops new fetches at `LINKEDIN_BUDGET_SECONDS` (3300) and counts the rest; known postings are never fetched.
- [X] T010 [US2] Implement the budget in `core/scrapers/boards/linkedin.py`: `MAX_DESCRIPTIONS_PER_RUN=60`, `LINKEDIN_BUDGET_SECONDS=3300`, `descriptions_capped` (no title pattern, C1). Makes T009 green.

## Phase 5: User Story 3 - A real stop costs only that run (P2)

- [X] T011 [US3] Tests first (RED) in `tests/test_ingest_linkedin_state.py` and `tests/test_linkedin_orchestration.py`: after `stopped_429` the next day's `get_source_schedule("linkedin")` returns run; a stale `scraper.linkedin.cooldown=pending` is ignored; `record_source_run("completed")` deletes a leftover cooldown key; `stopped_429` writes `last_run_date` only; the orchestrator (direct and API path) never emits or records `skipped_cooldown`; the once-a-day gate still skips a second run the same UTC day.
- [X] T012 [US3] Implement in `core/storage.py` (`get_source_schedule`: drop the `cooling_down` branch; `record_source_run`: no cooldown write on `stopped_429`, delete leftover on `completed`) and `core/scrape.py` (remove the two `cooling_down` blocks at the direct and API scheduler and the `_SKIP_TEXT` entry). `SOURCE_RUN_OUTCOMES` and the API enum keep `skipped_cooldown`. Makes T011 green.

## Phase 6: User Story 4 - Every run says what happened (P1)

- [X] T013 [US4] Tests first (RED): `run_report` has `requests`, `refusals`, `retries`, `pause_seconds`, `descriptions_capped` and the printed one-line summary shows them; `_source_run_event` carries them; `JobStorage.source_run_detail` format is pinned (exact string for a fixed report); `SourceRunEvent` validates an old body without the fields and a new one with them; direct vs API path produce the same stored detail line (extend the 051 identity test in `tests/test_ingest_linkedin_state.py`); `tests/test_api_ingest.py` posts the new event and the stored detail matches.
- [X] T014 [US4] Implement: report fields in `linkedin.py`, `_source_run_event` in `core/scrape.py`, `source_run_detail` in `core/storage.py`, `SourceRunEvent` in `api/schemas.py`; regenerate `api/openapi.json` and the web types in the same commit (`cd web && npm run generate:api && npm run check:api`). Makes T013 green.

## Phase 7: FR-008 and the probe

- [X] T015 Implement `TASK_TIMEOUTS["scrape"] = 7200` in `core/tasks.py` (makes T004 green); add a test that no HTTP request happens inside the LinkedIn waits (stubbed `sleep` asserts the ingest client is untouched, scraper stays pure).
- [X] T016 Probe (R9 / R-6, CTO C2, evals E1): tests first that `LinkedInScraper(..., probe=True)` slices to exactly 3 searches and 5 descriptions, the default is off, no environment variable is read in `linkedin.py`, and nothing in `docker-compose.yml`, `scripts/staging.sh` or `scripts/deploy.sh` sets the probe; implement the constructor argument in `linkedin.py` and the staging runner `scripts/linkedin_probe.py` (run with `docker compose exec` on staging; logs per request: kind, HTTP status, retry number, pause before it; counts only, no posting content).
- [X] T017 [P] Docs: `docs/infrastructure.md` (LinkedIn pacing, retry rule, 55-minute guard, the 7200 s scrape timeout and its trade-off (C3), and the knobs: three pause ranges, two retry limits, the budget), `docs/migration-checklist.md` entry for 057 (cooldown key ignored, no prod write), `CLAUDE.md` scrapers line if needed.
- [X] T018 Full local run: `ruff check .`, `python -m pytest tests/`, web `npm run generate:api && npm run typecheck && npm run lint && npx vitest run && npm run build`, `bash -n scripts/deploy.sh scripts/staging.sh`; `lint.py`, `graph.py` and `select.py` untouched (no diff against main).

## Phase 8: Release

- [X] T019 **STOP: post-implementation evals gate** (agent `evals`): acceptance criteria and definition of done; record in `reviews/evals-final.md`; fix findings.
- [X] T020 Release candidate: commit, push the branch, CI green on **both workflows for the exact SHA** (`gh run view`, not `gh run watch`; web runs because the types change).
- [X] T021 Staging on that exact SHA from the newest prod backup (`scripts/staging.sh up <full-sha>` or the branch's copy), LinkedIn off before any probe; run quickstart steps 1 to 4; report counts and PASS/FAIL only.
- [X] T022 **STOP: the PO's go for the staging probe** (real LinkedIn requests from the staging container, 3 searches and 5 descriptions, through `python -m scripts.linkedin_probe --staging`; the runner builds the scraper directly and writes nothing, so the staging LinkedIn switch stays off). On the go: run quickstart step 5, report counts only (requests, refusals, retries, pause_seconds, descriptions) plus the per-request table (kind, HTTP status, retry number, pause before it; E1).
- [ ] T023 **STOP for the PO's merge approval.** Then tear staging down (I started it), `git merge --ff-only <full-sha>` onto `main` in `/Users/jeanclaudevd/AI-Suite/job_agent-main` (refuse non-ff; merge `main` into the branch first and re-run CI if `main` moved), tell the PO to push `main` himself. **Do not deploy.**
- [ ] T024 **STOP for the PO's explicit deploy go** (merge approval is not the deploy go). On the go: `./scripts/deploy.sh` on verva; verify `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA, `/api/health` shows that version, `tailscale serve status` lists `tcp 8501` and `/` and `/api` on 8443, containers up with no tracebacks, the LinkedIn switch untouched. If any step needs a prod data or schema write: stop and ask.
- [ ] T025 Watch (read-only, 7 daily runs after the PO flips or keeps the LinkedIn switch): report runs completing 29 searches, new LinkedIn jobs per day, refusals/requests, LinkedIn duration (SC-001 to SC-003); the PO decides slower pacing versus fewer searches above 20% refusals. **Stop rule (E2)**: two `stopped_429` runs in a row, or refusals above 20% over any 3 runs, are reported at once (no waiting for day 7); the agent never changes the switch or the constants on prod. **E3**: the first 3-5 runs hit the budget of 60 (`cap_hit` true): expected, not a failure; SC-001 counts completed searches, not an empty backlog. **PO note**: if descriptions are refused at 30% or more in the first runs, propose raising `DETAIL_PAUSE` to (25, 45); never change it without the PO's go.

## Dependencies and order

- T001 and T002 are done (gates passed 2026-12-20); T003 onward may start. T003 and T004 are independent and first. US1 (T005-T006) and US2 (T007-T010) both change `linkedin.py`: run them in order. US3 (T011-T012) touches `storage.py`/`scrape.py` and can follow US1. US4 (T013-T014) comes after US1-US3 because the report reads their counters. T015 follows T004; T016 after T010. T018 before T019; T019 before T020.
- STOPs: T001 (CTO), T002 (evals and the three defaults), T019 (evals-final), T022 (probe go), T023 (merge approval), T024 (deploy go).
- Parallel: T003, T004, T017.

## Implementation strategy

MVP is US1 + US2 (T003-T010): they remove the cause of the failure. US3 and US4 follow in the same release (small, same files). One release; no partial deploy.
