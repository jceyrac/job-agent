# Implementation Plan: LinkedIn polite scraping

**Branch**: `051-linkedin-polite-scraping` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/051-linkedin-polite-scraping/spec.md` (PO review of 2026-12-14 folded in: A1, A2, A5, FR-012 accepted; A8 changed to add "chef de produit" for France only).

**Status**: Plan for CTO review. No tasks, no code. Stops here by PO instruction.

## Summary

LinkedIn is blocking verva's address because one pipeline run asks it for up to 1,470 pages, three times a day, 95% of them description pages for jobs we already hold. The plan makes the LinkedIn source small, slow and self-stopping:

1. **Static list** inside the LinkedIn scraper: 4 English terms × 6 countries + "chef de produit" × France = **25 searches** (no longer read from the ingestion scope).
2. **Two-phase fetch.** Phase 1 asks jobspy for listings only (no descriptions). Phase 2 fetches a description only for URLs absent from `known_urls`, which the orchestrator injects from the ingest plan (scraper stays pure). Cap 150 per run.
3. **Pacing and stopping** inside the scraper: random 8–20 s between searches, 2–5 s between description fetches, stop at the first 403/429 (jobspy never raises on those: they arrive in `df.attrs["errors"]` / `warnings`, which is how the scraper detects them).
4. **Schedule and cooldown on the platform side**: three `config` keys (`scraper.linkedin.last_run_date`, `.cooldown`, `.last_outcome`), read through the plan (`source_schedule`) and written through one new event (`source_run`) by the single writer (API) or by the same `JobStorage` method on the direct path.
5. **Traceback logging** around each search (term, country, type, full traceback).

Expected load: at most **54 listing requests + one per unknown job**, once a day (≈ 75 requests/day against ≈ 4,410), the catch-up run at most 54 + 150.

## Technical Context

**Language/Version**: Python 3.11 (existing), pydantic v2 / FastAPI (existing). **No new dependency.**

**Primary Dependencies**: `python-jobspy==1.5.0` (pinned in `requirements.txt`; the local `.venv` has 1.1.82, so every jobspy fact below was read from the prod image `job-agent-agent:latest`, not from the local install), `httpx` (ingest client), `requests`/`bs4` already transitive through jobspy.

**Storage**: SQLite via `JobStorage`. **No schema change, no migration**: platform state goes in the existing `config` key/value table; the known-URL list is a read over `jobs` (`source='LinkedIn'`, `last_seen` window, non-empty description).

**Testing**: pytest, stubbed jobspy and stubbed detail fetcher, injected clock and RNG, no network. Existing guards (scraper purity, API no-SQL, plan field-for-field, OpenAPI snapshot, identity direct-vs-API) stay green and are extended.

**Target Platform**: verva (Docker Compose; `agent` cron container + `api` + `worker`); staging on `:10000/api`.

**Project Type**: single Python project (core + api + scripts); no `web/` or `tracker/` change.

**Performance Goals**: request volume, not latency. Steady run ≤ 54 listing requests + unknown descriptions; catch-up ≤ 54 + 150. Wall-clock about 10 minutes steady, about 20 minutes catch-up (pauses dominate; see research R8).

**Constraints**: scraper purity (Constitution VIII, guard `tests/test_scraper_purity.py` bans `core.storage`, `get_config`, `set_config` under `core/scrapers/`); API is the single writer with no SQL in `api/`; direct path must behave the same (FR-012).

**Scale/Scope**: one source, ≈ 25 searches/day, ≈ 140 LinkedIn rows seen per 14 days today (so the known list is a few hundred URLs, bounded at 5,000).

## Grounding in the real code

| Concern | Where it is today | What changes |
|---|---|---|
| LinkedIn scraper | `core/scrapers/boards/linkedin.py`: `terms = job_filter.titles or SEARCH_TERMS_LINKEDIN`, `locations = self._locations or LINKEDIN_LOCATIONS`, `scrape_with_timeout(90, …, linkedin_fetch_description=True)`, `time.sleep(4)`, `except Exception as e: print(…)` | Static `LINKEDIN_SEARCHES` (25 pairs), listing-only call, own pacing, stop detection, known-URL gate, traceback, `run_report` attribute. `job_filter.titles` and injected `locations` are no longer read by LinkedIn. |
| Orchestration, API path | `core/scrape.py::_run_broad_scrape_via_api` (loop at ~L770), `_api_scraper_kwargs` (L222: `{"locations": plan["search_locations"]}` for LinkedIn) | Skip gate from `plan["source_schedule"]`, kwargs `known_urls` from `plan["known_urls"]`, post `source_run` event after the scrape. |
| Orchestration, direct path | `core/scrape.py::_run_broad_scrape` (~L560), `_scraper_kwargs` (L75) | Same three things with the same `JobStorage` calls the router uses. One shared helper pair keeps the two loops identical. |
| Plan | `api/routers/ingest.py::get_plan`, `api/schemas.py::IngestPlan` (`ApiModel`, `extra="forbid"`) | Two additive fields with defaults: `known_urls`, `source_schedule`. |
| Events | `api/routers/ingest.py::submit_events`, `schemas.IngestEvent` discriminated union (`source_disabled`, `run`) | One more member: `source_run`. |
| Config accessors | `JobStorage.get_config/set_config` (used by `_enabled_sources` and the `source_disabled` handler) | New methods `get_source_schedule`, `record_source_run`, `get_known_urls`, built on them. |
| Batch write | `JobStorage.ingest_batch` → `_upsert_job_raw`: `ON CONFLICT(id) DO UPDATE SET last_seen, base_location, COALESCE(...)`; **`description` and `description_md` are not in the SET list** (core/storage.py ~L2296) | Known jobs can be submitted with no description: their `last_seen` is refreshed, the stored description is never touched. This answers FR-007's "never overwrite" requirement without any storage change. |
| URL form | `core/storage.py::normalize_url`: LinkedIn → `https://www.linkedin.com/jobs/view/<id>`; prod `jobs.url` and `canonical_url` are already that form for LinkedIn rows | `known_urls` carries the canonical form; the scraper extracts the numeric id with a local regex (it cannot import `core.storage`, purity guard). |
| Purity and parity guards | `tests/test_scraper_purity.py`, `tests/test_api_ingest.py::test_plan_field_for_field`, `tests/test_ingest_identity.py`, `tests/test_api_guard.py` (allow-listed `JobStorage` methods), `tests/test_api_openapi.py` | Extended, see Test strategy. `.claude/ingest_parity.sh` runs `--monitored-only` and does not exercise LinkedIn: unchanged and not a gate for this spec. |

## Constitution Check

*Gate before Phase 0, re-checked after Phase 1 design.*

- **I. Filet large, point de filtrage unique — PASS with a stated reading.** The principle says the ingestion scope is a platform parameter, never derived from a profile; the CLAUDE.md scraper rule says an aggregation board's source scope is a curated static list, never derived from `title_families` by matching. The LinkedIn list is exactly that: static, curated, versioned in git, LinkedIn-only, independent of every profile and of `config.ingestion_scope`. It narrows *what we ask LinkedIn for* (a rate-limiting measure, Principle VIII's "contraintes de rate-limiting distinctes"), and makes **no relevance judgement**: nothing is filtered after the fact, every posting returned is submitted and the scorer alone judges fit. The platform scope is untouched for all other sources. Cost accepted by the PO: Russia, Türkiye and the other French terms are no longer collected from LinkedIn (not from other sources).
- **VIII. Scrapers = pure functions — PASS.** The scraper reads no DB and no config: the known URLs arrive in the plan, the pacing clock and RNG are injected, and the 429 / counts go back to the orchestrator on an instance attribute (`run_report`), the same pattern as `report_disable` / `auto_disabled_reason`. The orchestrator, not the scraper, writes state (event to the API, or `record_source_run` on the direct path). The purity guard is not weakened. LinkedIn still runs on its own (`--source linkedin`, see open point O6).
- **X. Catalogue partagé / espace utilisateur — PASS.** The new state is platform-level (`config` keys of the ingest principal), the known-URL list is derived from the shared `jobs` catalogue and carries no user data, and nothing user-dependent is added to a catalogue entity. The ingest plan stays profile-free and user-free.
- **XI. Migration progressive — PASS.** Additive plan fields with defaults (an old client ignores them; a new client treats a missing field as "nothing known / always run"), an additive event member, no schema change, no contract removal. The existing flag `ingest_via_api` selects the path and both paths implement the behaviour (FR-012). The kill switch is the existing `scraper.linkedin.enabled`; rollback is a redeploy of the previous SHA or the switch. The definition of done is the repo's: next nightly cron OK, tracker smoke test, parity (identity) test green. The "backup before schema deploy" rule does not trigger (no schema change); a backup is still taken by the normal deploy.
- **VII. Sécurité d'abord — PASS.** No new secret or credential. The ingest token and its `ingest` scope are reused; the new event is gated like the others; request bodies stay capped at 64 KB for events (batch cap unchanged). The known-URL list is public job URLs.
- **IV / II / V / VI.** No LLM involved (IV); no improvement-path change (II); surgical edits: LinkedIn scraper, two blocks in `core/scrape.py`, the plan/event models, three `JobStorage` methods (V); a live check is part of the release (VI, see Release).

**Files the CLAUDE.md "never modify" list names, touched because this spec concerns them:** `core/scrape.py` (orchestration of the LinkedIn gate), `core/storage.py` (three read/write methods on `config`/`jobs`, no schema), and `core/scrapers/boards/linkedin.py` (the scraper itself). Not touched: `core/models.py`, `core/profiles.py`, `core/llm.py`, `core/scorer.py`, `core/main.py`, `tracker_views/shared.py`, `core/scrapers/base.py`.

**Gate result: PASS, no unjustified violation; Complexity Tracking is empty.** Post-design re-check: unchanged (the design added no new principle exposure; the only judgement call is the private-API choice in R3, tracked as O1).

## Design (decisions in research.md, entities in data-model.md, contracts in contracts/)

**Scraper flow (`LinkedInScraper.fetch`)**

1. Build the pair list from the static `LINKEDIN_SEARCHES` (deduplicated, case-insensitive), 25 pairs.
2. For each pair: pace (random 8–20 s after the first), call jobspy listing-only (`fetch_description` off) inside `scrape_with_timeout(90, …)`, read `df.attrs["errors"]` for a block signal. On a refusal apply the **bounded retry (O11)**: wait a random 20–40 s, repeat that one search once; if it is refused again, set `run_report.outcome = "stopped_429"`, record the pair index, **return what was collected so far**. A success resets the state. **A per-run cap of 3 retries applies** (CTO, O11): the 4th refusal-that-would-be-retried stops the run instead.
3. Convert rows with the existing `dataframe_to_postings` / `add_unique` (unchanged).
4. After listings: unknown = postings whose canonical id is not in `known_urls` (listing order, i.e. most recent first), capped at 150. For each: pace 2–5 s, fetch the description through the detail adapter (R3); on a refusal apply the same bounded retry (one repeat of that single description request after 20–40 s, then stop as in step 2); on a failed fetch drop the posting from this run (it stays unknown and is retried tomorrow). Known postings are returned with no description (their stored row is never touched).
5. Any exception inside one pair: print `term`, `country`, exception type and `traceback.format_exc()` and continue (unless it is the block signal).
6. Fill `run_report` (outcome, searches done, listings, descriptions fetched, known skipped, failed, cap hit) and return.

**Orchestrator (both paths, one shared helper pair)**

- *Before*: `schedule = plan["source_schedule"].get(slug)` (API) / `db.get_source_schedule()` (direct). `run: false` → print `⚠️ [LinkedIn] skipped — <reason>`; if the reason is `cooling_down`, send `source_run(outcome="skipped_cooldown")`. Then `continue` (skipped sources cost nothing).
- *After*: read `scraper.run_report`; send `source_run` with the outcome (`completed` or `stopped_429`) and counts; the existing filter/dedup/batch steps run unchanged on whatever was returned. A stop does not abort the other sources.
- A crash between fetch and event leaves `last_run_date` unset, so the next pipeline run re-runs LinkedIn: bounded (one extra run) and preferable to losing the state silently.

**Platform state (config keys, written only by `JobStorage.record_source_run`)**

| Outcome event | `last_run_date` | `cooldown` | `last_outcome` |
|---|---|---|---|
| `completed` | today (UTC, server clock) | unchanged (absent) | `completed <date> searches=… new_desc=…` |
| `stopped_429` | today | set to `pending` | `stopped_429 <date> at search N/25` |
| `skipped_cooldown` | today | cleared | `skipped_cooldown <date>` |

`get_source_schedule("linkedin")` returns `run=false, reason="already_ran_today"` if `last_run_date == today(UTC)`, else `run=false, reason="cooling_down"` if `cooldown == pending`, else `run=true`. Day D: 429 at 07:00 → `last_run_date=D`, cooldown set. Day D+1 07:00 → eligible by date but cooling → skipped event → cooldown cleared, `last_run_date=D+1` (so 11:00 and 16:00 skip as "already ran today"). Day D+2 → runs. That is exactly A1 and A2.

**"First run of the UTC day"** is *first run that reaches LinkedIn*, not the literal 07:00 run: if 07:00 fails before the LinkedIn step, the 11:00 run does it (no lost day). Flagged O3.

## Test strategy (no network anywhere)

Scraper (`tests/test_linkedin_polite.py`, injected `sleep`, `rng`, stubbed `scrape_jobs`, stubbed detail adapter): 25 pairs, no duplicate pair, "chef de produit" only with France, no Russia/Türkiye; pause bounds (every recorded sleep in [8,20] between searches, [2,5] between details, values vary under a seeded RNG); bounded retry (O11): first refusal → one repeat after a recorded sleep in [20,40], success on the repeat → run continues and no cooldown; second consecutive refusal → no call after it, partial postings returned, `run_report` says where, cooldown set; same for a detail request; a success between two refusals resets the state; 403 treated like 429; "blocked?" empty-page error treated as a block; non-block error → traceback logged with term and country and the run continues; description fetched only for unknown ids; known id with a different URL spelling is recognised; cap at 150 with the rest left for tomorrow; failed description → posting not returned; empty/absent `known_urls` → everything unknown, no crash; `job_filter.titles` and injected `locations` ignored.

**CTO conditions (reviews/cto.md)**: **C1** one end-to-end test from a JobSpy fixture (listing-only + selective description fetch) through the orchestrator's real payload builder → `POST /v1/ingest/batch` → DB, asserting `description`, `description_md`, `last_seen` for known jobs, and that known jobs are sent without a description fetch (same shape as `tests/test_ingest_description_md_e2e.py`, the 050 lesson). **C2** a test counts the HTTP calls of a simulated run (25 searches, N unknown jobs) and fails above 54 listing + N description + 3 retries. **O1 guard**: a test that fails loudly if the signature of jobspy's private `_fetch_details` changes (jobspy stays pinned to 1.5.0). The retry cap of 3 has its own test (4th would-be retry stops the run).

Storage/API (`tests/test_ingest_linkedin_state.py`, extend `test_api_ingest.py`, `test_api_guard.py`, `test_api_openapi.py`): `get_source_schedule` for every state transition and midnight rollover with an injected `today`; `record_source_run` writes the three keys exactly as in the table; `get_known_urls` window, non-empty-description filter, canonical form, 5,000 cap, newest first; plan returns the two new fields and old fields unchanged (`test_plan_field_for_field` extended); `source_run` event accepted with the `ingest` scope only, rejected for a non-scheduled source, capped at 64 KB, logged without body; OpenAPI snapshot updated; guard allow-list gains exactly the three methods.

Orchestration parity (`tests/test_ingest_identity.py` pattern): direct path vs API path with the same seeded DB and the same stubbed LinkedIn produce the same plan slice, the same submitted postings, the same state keys. Also: a scraper with `run: false` is not constructed; plan without the new fields (old server) behaves as "run, nothing known"; skipped-cooldown clears the flag.

Existing test that must change deliberately: `tests/test_scraper_purity.py::test_linkedin_uses_injected_locations` asserts LinkedIn uses injected locations; it becomes "LinkedIn ignores injected locations and uses the static list" (a spec-mandated behaviour change, not a weakening of the purity guard, which stays byte-identical).

Contract test for the library coupling (R3): asserts the pinned jobspy exposes what the detail adapter uses and that `python-jobspy==1.5.0` is still pinned, so an upgrade fails in CI instead of in prod.

## Evals gate and release

- **Before `/speckit-implement`:** CTO review (`reviews/cto.md`) of this plan, then the evals gate (`reviews/evals.md`) because the spec changes the API plan and event contract. PASS required; the evals verdict is written only by the evals agent. UX gate: not applicable (no tracker or `web/` change, no mockup).
- **Release (full process, `docs/migration-checklist.md`):** work on this branch; CI green on the exact full SHA (`ci_gate.py` enforces for staging/merge/deploy); `scripts/staging.sh up <full-sha>`; on staging **LinkedIn stays switched off** and is exercised by the stubbed tests only, because a staging run from verva would add traffic from the very address that is blocked; `git merge --ff-only <full-sha>` onto `main` (refuse non-ff); `./scripts/deploy.sh` on verva; `tailscale serve status` still lists `tcp 8501` and `https 8443 /api`; `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA; next nightly cron OK; tracker smoke test; identity/parity test green; `scripts/health_check` OK.
- **C3 (CTO): the once-a-day schedule is a separate crontab change made before this ships** (done 2026-12-14: one agent run at 16:30 UTC; health-check age threshold already 26 h). The in-code once-a-day gate stays as protection for manual runs.
- **Re-enable is a PO action, not part of the release (C4).** The catch-up run is watched (≤ 54 listing + 150 descriptions + ≤ 3 retries). After the release is verified, Jean Claude flips `scraper.linkedin.enabled` to `true` (`scripts/scraper_toggle.py`). I watch the first run (requests per the log, any refusal, state keys, new-job count) and report. Validation of SC-001/SC-002 starts then; SC-001's fallback (a refusal stops the run after one request and the cooldown works) is itself acceptable evidence that the guard works. Rollback: set the switch back to `false` (instant), or redeploy the previous SHA.

## Project Structure

### Documentation (this feature)

```text
specs/051-linkedin-polite-scraping/
├── spec.md
├── plan.md              # this file
├── research.md          # decisions R1–R10 with alternatives
├── data-model.md        # state keys, plan fields, event, run report
├── quickstart.md        # validation scenarios and the PO re-enable runbook
├── contracts/
│   └── ingest-plan-and-events.md
├── checklists/requirements.md
└── reviews/             # cto.md, evals.md (written by the agents)
```

### Source code (expected touch points; exact list is for `/speckit-tasks`)

```text
core/scrapers/boards/linkedin.py      # static list, two-phase fetch, pacing, stop, traceback, run_report
core/scrapers/boards/_linkedin_detail.py   # new: detail-fetch adapter (R3)
core/scrape.py                        # both broad-scrape loops + _scraper_kwargs/_api_scraper_kwargs + client event
core/storage.py                       # get_source_schedule, record_source_run, get_known_urls (no schema)
api/schemas.py                        # IngestPlan +2 fields, SourceRunEvent in IngestEvent
api/routers/ingest.py                 # plan fields, source_run handler
tests/                                # files named in Test strategy; updated purity/guard/openapi tests
docs/                                 # ingestion/ops note: schedule, cooldown, how to reset, how to re-enable
```

## Risks and open points for the CTO

Each has options and a recommendation.

- **O1 — How to fetch a description for a known-unknown job without jobspy fetching all or none (R3).** jobspy 1.5.0 has no public single-job call; `linkedin_fetch_description` is all-or-nothing per search (and deprecated in favour of `fetch_description`). *A*: drive jobspy's private `LinkedIn._fetch_details` from an adapter (byte-identical description fields; breaks silently on upgrade, mitigated by the `==1.5.0` pin and a CI contract test). *B*: our own GET + parse of the job page (no private API, but a second parser and a different markdown, so `description_md` for new jobs would drift from history). *C*: listing-only and no descriptions (the extractor and scorer would work from title/company only: rejected, quality loss). **Recommend A, behind a first spike task** (drive the adapter against a stub session on the prod image's 1.5.0, no LinkedIn traffic); fall back to B only if the spike shows the internal state cannot be built outside `scrape()`.
- **O2 — Which refusals stop the run.** jobspy's own hint says 403 and 429 are both "blocked". *A*: stop on 429 only (literal PO text). *B*: stop on 403 and 429, plus the "unexpected page with no jobs (blocked?)" signal. **Recommend B**: they are the same condition from LinkedIn's side and continuing on a 403 is the behaviour we are removing. The cooldown still triggers only on these.
- **O3 — "First run of the day" semantics.** *A*: literally the 07:00 UTC run. *B*: first run that reaches LinkedIn (state-based). **Recommend B**: a failed 07:00 does not cost a day; no extra request is possible since the state flips once LinkedIn actually ran.
- **O4 — Dropping postings whose description fetch failed.** Because `ingest_batch` never updates `description` on conflict, a job stored without a description would stay description-less forever. *A*: submit it anyway (title/company known, description empty). *B*: drop it for this run so it is retried tomorrow while still unknown. **Recommend B** (and `get_known_urls` excludes empty descriptions as a second safeguard). Cost: such jobs appear a day later.
- **O5 — Re-run and reset path.** After a 429 the PO may want to retry the same day, or clear the state. *A*: no tooling; document the one-line `set_config` reset (what was used for the switch today). *B*: add a small `scripts/` command. **Recommend A** for now (smaller diff); revisit if the cooldown fires in practice.
- **O6 — `--source linkedin` and manual runs.** A manual single-source run must not defeat the once-a-day rule silently. *A*: manual runs obey the schedule gate too. *B*: add `--force` bypassing the date gate but never the cooldown. **Recommend A** in this spec (no new flag); a deliberate retry uses O5's reset.
- **O7 — Threads that outlive a timeout.** `scrape_with_timeout` abandons the worker thread on timeout (`executor.shutdown(wait=False)`), so a timed-out search can keep requesting pages in the background while the loop moves on, breaking the request ceiling. Listing-only searches of 15–25 results take about 15–30 s against a 90 s timeout, so this should not trigger in a normal run, but under throttling it can. *A*: leave as is and log the timeout as a stop signal. *B*: treat a timeout as a block (stop the run). **Recommend B**: a timeout is a symptom of throttling, and stopping removes the risk without new machinery.
- **O8 — Window and results sizes.** `hours_old=240` and 25/15 results stay as today (A4). A 72 h window would cut unknown fetches after the catch-up but also drops posts a daily run could still pick up; not proposed, listed for completeness.
- **O9 — Residual risk.** The block is per address and may not lift at lower volume. The design limits the damage of finding out to two refused requests (O11), but SC-002 can still fail for reasons outside the code. The honest fallback is a proxy, which the PO excluded; it would be a new spec.
- **O11 — Bounded retry instead of stop-on-first-refusal (PO decision 2026-12-14, replaces the literal "stop on first 429" of FR-004).** Evidence (research R11): in a same-address A/B from verva, jobspy 1.1.82 got through 21 refusals by retrying with growing waits and returned 15/15 rows with descriptions, while 1.5.0 (no retry) failed on the first refusals. Rule: a refused request (429/403/blocked page, per O2) is repeated **once** after a random 20–40 s wait; a success clears the state; a **second consecutive refusal** stops LinkedIn for the run and sets the existing one-day cooldown (next daily run skipped). jobspy stays pinned to 1.5.0 (no downgrade: 1.1.82 needs `numpy==1.26.3` and `tls-client`). The retry is ours, in the scraper, with injected `sleep`/`rng`, because 1.5.0 never retries. Consequences for the CTO: (1) *listing retry cost*: re-calling `scrape_jobs` restarts the search at page 1, so one retry re-requests the pages already fetched (max 2 for a 15–25 result search); (2) *ceiling*: a stopped run costs at most 2 refused requests instead of 1, but with refusals alternating with successes the retry count is not bounded by the rule alone. *A*: rule exactly as decided. *B*: add a per-run cap on retries (e.g. 3 repeats, then stop). **Recommend B as a safety net** (FR-009's ceiling stays provable: ≤54 + unknown descriptions + 3 repeats); if the PO prefers A, the ceiling is stated as "plus one repeat per refused request". (3) FR-004, US2 scenario 4, the edge case and SC-005 in the spec are updated to match.
- **O11 decision (CTO review, 2026-12-14): B accepted**: the per-run cap is **3 retries**. Request ceiling becomes ≤ 54 listing + one description per unknown job (≤ 150) + ≤ 3 retries.
- **O10 — Unexplained "float" error.** Traceback logging is diagnostic only. With listing-only requests the row conversion path changes (descriptions are absent at that point), so the error may disappear or move; either outcome is information. No fix is planned until a traceback exists.

## Complexity Tracking

No constitution violation to justify. One deliberate coupling to flag instead (O1): an adapter over a private function of a pinned third-party library, contained in one module with a contract test.

## Constitution Check (post-implementation, T032)

- **I — static curated scope.** `LINKEDIN_SEARCHES` is a literal tuple (4 terms × 6 countries + `chef de produit`/France), deduplicated; `job_filter.titles` and injected `locations` are ignored (`test_run_uses_the_static_list_and_ignores_filter_titles_and_locations`, `test_linkedin_ignores_injected_locations_and_uses_the_static_list`). Nothing is derived from a profile or `title_families`.
- **VIII — pure scrapers, plan injection.** `linkedin.py` and `_linkedin_detail.py` import neither `core.storage` nor read config (the purity source scan stays byte-identical and green). Known URLs arrive through the plan (`known_urls`), the outcome leaves through `run_report`; state is written only by `JobStorage.record_source_run` (direct path) or `POST /v1/ingest/events` `source_run` (API path).
- **X — shared catalogue vs user space.** Schedule and cooldown are platform `config` keys; `known_urls` reads only catalogue columns (`jobs.source/url/last_seen/description`); no user-scoped data is touched or exposed.
- **XI — progressive, app operational.** Additive plan fields and an additive event member; a plan without them means "run, nothing known"; no schema change; LinkedIn stays switched off on release (PO re-enables); the OpenAPI snapshot diff is additive only.

Deviations recorded during implementation:
- **Undescribed postings are not submitted** (O4 applied to a stop): on a stop, known postings and postings already described are kept; unknown postings with no description are left for the next run, because the stored `description` is never updated later. This narrows spec US2 scenario 1 ("jobs kept and saved") to those two classes.
- **A timeout stops the run at once** without the repeat (O7): an abandoned worker thread may still be requesting.
- **Plan lists every scheduled source** (`{"linkedin": []}` / `{"linkedin": {"run": true}}`) rather than omitting an empty entry.
- Extra touched files beyond plan.md's list: `core/scrapers/boards/_jobspy_helpers.py` (extracted `flatten_description`, behaviour unchanged), `.github/workflows/tests.yml` (installs the pinned jobspy so the O1 contract test runs in CI), `docs/linkedin-polite-scraping.md`.
- `.claude/ingest_parity.sh` (prod-only, live monitored scrape) was not run: it does not exercise the LinkedIn path; equivalence of the two paths is covered by `tests/test_linkedin_orchestration.py` (direct vs API).
