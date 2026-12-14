# Tasks: LinkedIn polite scraping

**Input**: `specs/051-linkedin-polite-scraping/` (spec.md, plan.md, research.md R1–R11, data-model.md, contracts/ingest-plan-and-events.md, quickstart.md, reviews/cto.md)
**Branch**: `051-linkedin-polite-scraping` (rebased on `main` after the 050 `description_md` fix `b983abe`). Check `git branch --show-current` before every commit.
**Tests**: required (FR-014, CTO C1/C2). **No network anywhere**: stubbed `scrape_jobs`, stubbed detail adapter, injected `sleep`/`rng`/`today`.

**Conventions**
- Commit rule (CLAUDE.md "Builder sessions"): tick every finished task; commit locally whenever `ruff check .` and `python -m pytest tests/` are both green. A task that is **red by design** (tests first) is ticked but committed together with the task that makes it green (marked "RED" below).
- LinkedIn stays **paused** (`scraper.linkedin.enabled=false`) throughout. No task touches prod LinkedIn traffic or flips the switch (C4 is the PO's action).
- Cron change (C3) is **already done** (one run at 16:30 UTC; health-check age threshold already 26 h). The in-code once-a-day gate stays for manual runs.
- Existing guards stay green and are only *extended*: scraper purity, API no-SQL, plan field-for-field, OpenAPI snapshot, direct-vs-API identity.

## Phase 1: Setup and spike (O1)

- [X] T001 Confirm branch `051-linkedin-polite-scraping`, `git status` clean except this feature's files, `main` ancestor check (`git merge-base --is-ancestor b983abe HEAD`), and record the baseline: `ruff check .` and `python -m pytest tests/` green (note the test count) in `specs/051-linkedin-polite-scraping/research.md` under a new "R12 — Baseline" line.
- [X] T002 Spike (no LinkedIn traffic): in a scratch script outside the repo (scratchpad), using the prod image's jobspy 1.5.0 (`docker run --rm --entrypoint python job-agent-agent:latest` on verva, or `pip download python-jobspy==1.5.0` wheel unzipped into a fresh dir and `python -I`), drive `jobspy.linkedin.LinkedIn._fetch_details` (or the exact private callable that fetches one job page) against a **stub HTTP session** returning a saved job-page HTML fixture. Determine: callable name and signature, what internal state it needs outside `scrape()`, and whether the returned description/`description_md` fields are byte-identical to what `scrape_jobs(fetch_description=True)` produces. Write the findings (names, signature, required state, result) to `research.md` section "R3 spike result".
- [X] T003 **STOP — go/no-go for Jean Claude** on O1: adapter A (drive `_fetch_details`) vs fallback B (own GET + parser). Do not continue past this task without his decision; record it in `research.md` R3. **Decided 2026-12-14: GO on adapter A with the session wrapper that records the HTTP status, the 1.5.0 pin and the T018 signature guard.**
- [X] T004 [P] Save a minimal LinkedIn listing fixture (2–3 jobs with NaN date and float description to reproduce the "float" shape) and a job-page HTML fixture under `tests/fixtures/linkedin/` (synthetic, no real personal data, no network capture of live traffic).

## Phase 2: Foundational platform state, plan and events (blocks all stories)

**Tests first (RED until the matching implementation task)**

- [X] T005 [P] RED — `tests/test_ingest_linkedin_state.py`: `get_source_schedule("linkedin")` for every state transition of data-model.md (switch ignored here, `already_ran_today`, `cooling_down`, run allowed, midnight rollover with an injected `today`, unparsable `last_run_date` treated as absent); `record_source_run` writes exactly the three keys (`scraper.linkedin.last_run_date`, `.cooldown`, `.last_outcome`) per outcome table (`completed`, `stopped_429`, `skipped_cooldown` clears cooldown and sets today); `get_known_urls`: 14-day window, non-empty description only, canonical `https://www.linkedin.com/jobs/view/<id>` form, newest first, 5,000 cap, other sources excluded.
- [X] T006 [P] RED — extend `tests/test_api_ingest.py`: `test_plan_field_for_field` gains `known_urls` and `source_schedule` with defaults `{}` and old fields unchanged; `source_run` event accepted with the `ingest` scope only, rejected for a non-scheduled source, capped at 64 KB, logged without body; a plan consumer given a plan **without** the new fields behaves as "run, nothing known".
- [X] T007 [P] RED — extend `tests/test_api_openapi.py` (snapshot: `IngestPlan` +2 fields, `SourceRunEvent` in `IngestEvent`) and `tests/test_api_guard.py` (no-SQL allow-list gains exactly the three new `JobStorage` methods, nothing else).

**Implementation**

- [X] T008 Add to `core/storage.py` (task concerns it; no schema change): `get_source_schedule(source, today=None)`, `record_source_run(source, outcome, today=None, summary=...)` (only writer of the three keys; uses `BEGIN IMMEDIATE` for any read-then-write), `get_known_urls(source, window_days=14, limit=5000)` returning canonical URLs via the existing `normalize_url`. Makes T005 green.
- [X] T009 Add to `api/schemas.py`: `SourceSchedule`, `IngestPlan.known_urls: dict[str, list[str]] = {}`, `IngestPlan.source_schedule: dict[str, SourceSchedule] = {}`, `SourceRunEvent` in the `IngestEvent` union (fields per data-model.md). Additive only.
- [X] T010 Add to `api/routers/ingest.py`: plan builder fills the two fields from `JobStorage` reads (no SQL in `api/`); `source_run` event handler calls `record_source_run`, ingest scope only, logs without body. Makes T006/T007 green; regenerate the OpenAPI snapshot deliberately and review the diff is additive.
- [X] T011 Add the client side in `core/scrape.py::_IngestClient`: a `send_source_run(...)` helper using the existing events endpoint; absent plan fields default to "run, nothing known". Commit T005–T011 together once green.

**Checkpoint**: platform state + plan contract done and green; no scraper behaviour changed yet.

## Phase 3: User Story 1 — A normal LinkedIn run is small and slow (P1) 🎯 MVP

**Independent test**: stubbed run issues ≤ 25 searches from the static list with pauses in bounds.

- [X] T012 [P] [US1] RED — `tests/test_linkedin_polite.py` (part 1): exactly 25 distinct pairs (4 terms × 6 countries + `chef de produit`/France only), no duplicate pair (case-insensitive), no Russia/Türkiye, `job_filter.titles` and injected `locations` ignored; every recorded inter-search sleep in [8,20] and inter-detail sleep in [2,5], values vary under a seeded RNG; `fetch_description` is off for listing calls.
- [X] T013 [P] [US1] Update `tests/test_scraper_purity.py::test_linkedin_uses_injected_locations` to "LinkedIn ignores injected locations and uses the static list" (deliberate spec-mandated change); the purity guard itself stays byte-identical.
- [X] T014 [US1] Rewrite the listing phase of `core/scrapers/boards/linkedin.py`: static `LINKEDIN_SEARCHES` (25 pairs, deduplicated), injected `sleep`/`rng`, listing-only `scrape_jobs(... fetch_description=False ...)` inside `scrape_with_timeout(90, …)`, existing `dataframe_to_postings`/`add_unique` unchanged, `run_report` dict; remove the old fixed `time.sleep(4)`/`(2)`. Makes T012 green (listing part). Commit T012–T014 together.

## Phase 4: User Story 3 — Descriptions only for unknown jobs (P1)

**Independent test**: with a known-URL list, only unknown ids trigger a description fetch.

- [X] T015 [P] [US3] RED — `tests/test_linkedin_polite.py` (part 3): description fetched only for unknown ids; a known id with a different URL spelling is recognised (canonical id); cap 150 with the rest left for tomorrow (`cap_hit`); failed description → posting not returned (O4); empty/absent `known_urls` → everything unknown, no crash; known postings returned without a description.
- [X] T016 [P] [US3] RED — **C1** `tests/test_linkedin_e2e_ingest.py`: JobSpy fixture (T004) listing-only + selective description fetch (stub adapter) → the orchestrator's **real** payload builder (`core.scrape._posting_payload`) → `POST /v1/ingest/batch` (`api_env`) → DB; assert `description`, `description_md` stored for new jobs, `last_seen` updated for known jobs, known jobs sent **without** a description fetch, and known jobs' stored description untouched. Same shape as `tests/test_ingest_description_md_e2e.py`.
- [X] T017 [US3] Create `core/scrapers/boards/_linkedin_detail.py` per the T003 decision (adapter over `_fetch_details`, or fallback parser), taking an injected session/`sleep`; pure (no DB, no `core.storage` import).
- [X] T018 [P] [US3] **O1 guard** `tests/test_linkedin_detail_contract.py`: asserts `requirements.txt` pins `python-jobspy==1.5.0`, the private callable exists with the expected signature (fails loudly on upgrade), and the adapter returns the same description fields as the fixture expectations.
- [X] T019 [US3] Implement phase 2 of `linkedin.py::fetch`: unknown = canonical ids not in `kwargs["known_urls"]` (listing order, cap 150), pace 2–5 s, adapter call per unknown job, failed fetch dropped, `run_report` counters. Makes T015/T016 green. Commit T015–T019 together.
- [X] T020 [US3] Orchestrator wiring in `core/scrape.py`: pass `known_urls` and `source_schedule` through `_scraper_kwargs` (direct path, from `db.get_known_urls`/`db.get_source_schedule`) and `_api_scraper_kwargs` (plan fields) so both loops behave identically (FR-012); a scraper whose schedule says `run: false` is **not constructed**, prints `⚠️ [LinkedIn] skipped — <reason>`; after fetch, read `scraper.run_report` and send/record the `source_run` event on both paths. Keep `_posting_payload` as the only payload builder.
- [X] T021 [P] [US3] Extend `tests/test_ingest_identity.py` (pattern): direct path vs API path with the same seeded DB and same stubbed LinkedIn produce the same plan slice, same submitted postings, same state keys; `.claude/ingest_parity.sh` still passes. RED until T020; commit with T020.

## Phase 5: User Story 2 — Refusal handling, bounded retry, cooldown (P1)

**Independent test**: stub LinkedIn to refuse at a chosen request; assert one repeat, then stop, cooldown set, next daily run skipped.

- [X] T022 [P] [US2] RED — `tests/test_linkedin_polite.py` (part 2, **O11**): first refusal → one repeat after a recorded sleep in [20,40]; success on the repeat → run continues, no cooldown; second consecutive refusal → no further call, partial postings returned, `run_report` says the search/stage, `stopped_429`; same for a description request; a success between two refusals resets the state; **per-run cap of 3 retries** (the 4th would-be retry stops the run); 403 and the "blocked?" empty-page signal count as refusals (O2); a timeout counts as a refusal (O7); listing retry re-calls the search once (page-1 restart accepted).
- [X] T023 [P] [US2] RED — **C2** `tests/test_linkedin_request_budget.py`: a simulated full run (25 searches, N unknown jobs, a mix of refusals) counts HTTP calls through the stubs and fails above `54 listing + N description + 3 retries` (N ≤ 150).
- [X] T024 [P] [US2] RED — orchestration tests in `tests/test_ingest_linkedin_state.py` / `tests/test_ingest_identity.py`: 429-stop sets `cooldown=pending` and `last_run_date=today`; next day's run is `skipped_cooldown` (event sent, cooldown cleared, `last_run_date` updated), the day after runs; two runs on the same day → second skipped `already_ran_today`; `--source linkedin` manual run obeys the schedule (O6); switch off changes no state (FR-013).
- [X] T025 [US2] Implement the bounded retry and stop logic in `linkedin.py` (shared helper for listing and detail: refusal detection from `df.attrs["errors"]`/adapter result, one repeat after `rng.uniform(20,40)`, counter capped at 3, stop → `run_report.outcome="stopped_429"`, return collected postings). Makes T022/T023 green.
- [X] T026 [US2] Make T024 green: ensure `record_source_run` + event flow on both paths produce the state table exactly; verify the "crash between fetch and event leaves `last_run_date` unset" behaviour is documented in the test. Commit T022–T026 together.

## Phase 6: User Story 4 — A failure leaves a trace (P2)

- [X] T027 [P] [US4] RED — `tests/test_linkedin_polite.py` (part 4): an unexpected exception inside one search prints term, country, exception type and a full traceback (captured stdout/log) and the run continues with the next search; a refusal is **not** logged as an unexpected error.
- [X] T028 [US4] Wrap each search in `linkedin.py` with `traceback.format_exc()` logging (O10, diagnosis only, no speculative fix). Makes T027 green; commit together.

## Phase 7: Polish, docs and gates

- [X] T029 [P] Docs: update `docs/infrastructure.md` (or the ingestion/ops note named in plan.md) with the once-a-day schedule, cooldown and state keys, the **one-line reset** (O5: `JobStorage.set_config` for `scraper.linkedin.cooldown`/`last_run_date`), and the **PO re-enable runbook** (C4: verify release, flip `scraper.linkedin.enabled` to `true` with the one-line `set_config` documented in `docs/linkedin-polite-scraping.md` — NOT `scripts/scraper_toggle.py all-on`, which enables every source — watch the catch-up run ≤ 54 listing + 150 descriptions + ≤ 3 retries, rollback = set `false`). Documentation only: no task flips the switch.
- [X] T030 [P] Update `quickstart.md` if any command changed during implementation; update the user-facing run summary line only if the orchestrator prints LinkedIn run-report lines (FR-011) and verify the line format against the log.
- [X] T031 Full gate: `ruff check .` and `python -m pytest tests/` green; scraper purity guard, API no-SQL guard, plan field-for-field, OpenAPI snapshot, identity test and `.claude/ingest_parity.sh` all pass; `git diff main --stat` shows only the touch points listed in plan.md plus tests and docs.
- [X] T032 Constitution re-check against the diff (I static curated list, VIII pure scrapers/no `core.storage` import in scrapers, X, XI app operational after the step) and write the result as a short note appended to `plan.md` "Constitution Check (post-implementation)".
- [x] T033 **STOP — post-implementation evals for Jean Claude / evals agent** (`reviews/evals.md` final gate). PASS required before release. The evals verdict is written only by the evals agent.

## Phase 8: Release (full process, `docs/migration-checklist.md`)

- [x] T034 Push the branch; wait for CI green **on the exact full SHA** (`gh run list --branch 051-linkedin-polite-scraping`; `ci_gate.py` enforces).
- [x] T035 Staging on the exact SHA: `scripts/staging.sh up <full-sha>` with **LinkedIn switched off**; run the quickstart checks that need no LinkedIn traffic (plan fields present, `source_run` event accepted on the staging API, identity of direct vs API path with the stub); `scripts/staging.sh down`.
- [x] T036 **STOP — merge approval for Jean Claude.** Show `git log --oneline main..HEAD`, the CI result for the exact SHA, and the staging result. Proceed only on his explicit approval.
- [ ] T037 `git merge --ff-only <full-sha>` onto `main` (refuse non-ff), push; `./scripts/deploy.sh` on verva outside the 16:30 UTC run window (no `agent-run` container running); **pre-deploy check (evals A2): `git -C /opt/job-agent rev-parse HEAD` is `b983abe` or a descendant of it (the 050 `description_md` fix is live on prod; verified deployed 2026-12-14) and a probe shows `_posting_payload` carries `description_md` in the running agent image**; after deploy verify `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA, `tailscale serve status` still lists `tcp 8501` and `https 8443 /api`, API `/health` 200, `scraper.linkedin.enabled` still `false` and the three state keys absent.
- [ ] T038 Hand over to the PO: report the verified release and the runbook (T029). **Re-enabling LinkedIn is Jean Claude's action (C4)**; after he flips it I watch the first run and report (requests per log, refusals, state keys, new-job count). **Follow-up reports (evals A1, SC-001/SC-002):** after **7 daily LinkedIn runs** report any 429s, retries used, stops and cooldowns (SC-001), **the number of days `cap_hit` tripped** (if more than once, reorder the unknown jobs country-first or round-robin so the last terms and `chef de produit` are not always starved), and the `no_id` count; after **14 days** report new LinkedIn jobs per day against the November range of 20–60 on active days, with no 3 consecutive zero days (SC-002). These are read-only checks of the run logs and the DB.

## Dependencies and order

- Phase 1 spike → **T003 stop** → Phase 2 (T005–T007 parallel red tests, then T008 → T009 → T010 → T011).
- Phase 3 (US1) needs Phase 2 only for kwargs plumbing in T020; T012–T014 can start after T003.
- Phase 4 (US3) needs T003 decision and T014 (same file). T020/T021 need Phases 2 and 3.
- Phase 5 (US2) needs T014/T019 (same file `linkedin.py`) and T011/T020 for state flow.
- Phase 6 (US4) any time after T014; same file as US1/US2, so sequential edits.
- Phase 7 → T033 stop → Phase 8.
- Tasks touching `linkedin.py` (T014, T019, T025, T028) are sequential; test files differ, so the RED tasks marked [P] can be written in parallel.

## Parallel examples

- After T003: T004, T005, T006, T007 together (different files).
- Red tests: T012 + T015 + T016 + T022 + T023 + T024 + T027 (different files or sections written before their implementation).
- Docs T029 + T030 alongside T031 prep.

## Implementation strategy

- **MVP = Phases 1–3 + the stop rule of US2**: static small list, pacing, plan-driven schedule gate. But LinkedIn must not be re-enabled before US2/US3 ship, so the release is the whole set (spec FR-001..FR-014).
- Order of value: platform state/plan (Phase 2) → small slow run (US1) → unknown-only descriptions (US3, biggest request reduction) → refusal handling (US2) → trace (US4).
- Stops: T003 (spike go/no-go), T033 (post-implementation evals), T036 (merge approval). Evals gate (pre-implement) runs before T001.
