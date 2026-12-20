# Research: LinkedIn pause and continue (spec 057)

Read-only. No LinkedIn request was sent for this research; jobspy 1.5.0 was read from the prod image (`job-worker`, `/usr/local/lib/python3.11/site-packages/jobspy`, pinned by `requirements.txt:10`).

## R1. jobspy 1.5.0 `offset` on the LinkedIn guest search (spec assumption: verified)

**Decision**: use `results_wanted=10` for every search call and `offset=10` for the second Switzerland call. Both behave as documented.

**Evidence** (`jobspy/linkedin/__init__.py`, `linkedin/constant.py`):
- `scrape_jobs(..., offset: int | None = 0, ...)` exists (`jobspy/__init__.py:79`); the value reaches `ScraperInput.offset`.
- `first_start = start = scraper_input.offset` (line 62). The request is `GET /jobs-guest/jobs/api/seeMoreJobPostings/search` with `start=<start>` and the page size `jobs_per_page = 10` (constant.py:5).
- Loop: `while len(job_list) < results_wanted and start < max_results (1000)`. With `results_wanted=10` and a full page of 10 cards the loop exits after **one request**; `start += 10` and the inter-page `time.sleep(random.uniform(3, 7))` (line 66-67, `delay = (3, 7)`) only happen when a second page is wanted. So today's `results_wanted=15/25` means 2 or 3 back-to-back listing requests 3-7 s apart inside one call: the burst the spec removes.
- `offset=10` gives `start=10`: the second page, as its own paced call. It is not rounded: this differs from the old 1.1.82 build in the Mac venv (`start = offset // 10 * 10`), which is why tests must not depend on the locally installed jobspy (see R6).
- A refusal inside the loop: `check_status` raises `ValueError("response status code 429 (blocked: use a proxy)")` for 403/429 (`util.py:105-108`); the loop catches it, calls `self.fail(msg)` (stores `Scraper.error`) and breaks. `scrape_jobs` then returns the (partial or empty) frame with `attrs["errors"]["linkedin"]`: the same signal `_listing_refusal` reads today. An empty page that is not the known `empty_page` marker also calls `fail("unexpected page with no jobs (blocked?)")`, which matches the existing `"blocked"` marker.
- Consequence for the retry unit: with one page per call, a refusal means the single request was refused, so "retry the same request" is exactly "repeat the same search call". There is no half-finished multi-page state to resume.

**Alternatives**: keep `results_wanted=25` and slow jobspy's internal delay: rejected, `delay` is a class attribute inside the library and a monkey-patch on a pinned private detail is fragile. Pass `offset` only for Switzerland: chosen (spec FR-004).

## R2. Where the retry lives

**Decision**: change `_with_retry` in `core/scrapers/boards/linkedin.py` from "one repeat, run-wide cap 3" to "up to 3 repeats per request, run-wide cap 8 refusals, then `_Stop`". Counters: `requests` (every attempt sent), `refusals` (every refused attempt), `retries` (every repeat), `pause_seconds` (sum of every injected pause, including retry pauses).
- Request-level cap: a request refused on attempt 1 and 3 retries (4 attempts, 4 refusals) stops the run (`stopped_429`). Run-level cap: the 8th refusal in the run stops it, whichever request it hits.
- A timeout keeps 051's behaviour: stop at once, no repeat (the abandoned `scrape_with_timeout` thread may still be requesting).
- `RETRY_PAUSE = (60, 120)`, `SEARCH_PAUSE = (35, 55)`, `DETAIL_PAUSE = (15, 30)`; all injected through the existing `sleep`/`rng` seams, so tests run instantly and assert the recorded values.

## R3. Cooldown removal (FR-002), no prod write needed

**Where it lives** (`core/storage.py:4974-5046`):
- `get_source_schedule` returns `cooling_down` when `scraper.linkedin.cooldown == "pending"` and the day gate says run.
- `record_source_run("stopped_429")` sets `cooldown=pending`; `"skipped_cooldown"` clears it.
- `core/scrape.py:605-610` and `:817-821` (direct and API path) call `record_source_run(slug, "skipped_cooldown")` / submit that event when `cooling_down`.

**Decision**: delete the `cooling_down` branch in `get_source_schedule` and stop setting the key on `stopped_429`. A stale `cooldown=pending` value then has no reader: it is ignored on upgrade, so no prod write is needed (FR-002, and the agents-never-write-prod rule). `record_source_run("completed" | "stopped_429")` keeps writing `last_run_date` (the once-a-day gate). Leave the `skipped_cooldown` literal in `SOURCE_RUN_OUTCOMES` and in `SourceRunEvent.outcome` (never emitted any more) so the API enum does not shrink: removing it would be a contract break for no gain. A new test pins that nothing emits it.
- Optional hygiene (not required, no prod write by agents): `record_source_run("completed")` may `DELETE` a leftover `cooldown` key. It is a normal application write by the pipeline, not an agent write; decision: do it, it keeps the config table clean and is covered by a test.

## R4. One page per search and the search list

**Decision**: `LINKEDIN_SEARCHES` becomes a tuple of `(term, country, offset)`: the 25 curated searches at `offset=0` plus 4 `("<term>", "Switzerland", 10)` entries for the 4 PM terms (the 4 curated terms; "chef de produit" is France only), placed directly after their page-1 search so a refusal in between does not skip page 2 arbitrarily. Total = 29 search calls. `results_wanted=10` everywhere. Dedup of the search list keeps the `(term, country, offset)` key. The static curated list stays code-only (Constitution I; 051 FR-007); offset is a paging parameter, not a scope.
- A page-2 call can overlap page 1 (rankings shift between calls): `add_unique` already de-duplicates by URL.

## R5. Description budget (FR-005) and ordering

**Decision**: `MAX_DESCRIPTIONS_PER_RUN = 60`. Unknown postings are fetched PM-titled first, then the rest, each group in listing order. "PM-titled" must be a **static** module-level pattern (product manager/owner/lead, head of product, chef de produit, responsable produit, plus the common abbreviations), **not** `job_filter.titles` and not `core/title_gate.title_matches_profile`: CLAUDE.md forbids deriving a LinkedIn scope from profile titles ("judgement of fit = scorer only"). Ordering is a priority for a scarce fetch budget, not a prune: every unknown posting stays eligible and is returned by the 10-day window on the next run. Flagged to the CTO as a risk (R-3).
- `report["descriptions_capped"]` = unknown postings left unfetched (int; replaces the boolean `cap_hit` semantics but `cap_hit` stays in the report and event for compatibility: `cap_hit = descriptions_capped > 0`).
- **Wall-clock guard** (plan addition, to confirm): stop *starting* new description fetches once the LinkedIn source has run 55 min (`LINKEDIN_BUDGET_SECONDS = 3300`), counting the remainder in `descriptions_capped`; outcome stays `completed`. Reason: the nominal run is about 45 min, but the maximum pause arithmetic (R7) is about 70 min, above FR-008's 60 min. No new outcome value, so no enum change.

## R6. Test seams and the local jobspy mismatch

The Mac venv has jobspy 1.1.82; CI and prod have 1.5.0. Unit tests stub `scrape_with_timeout` and the detail fetcher (`tests/_linkedin_fakes.py`), so they do not depend on the library version. One guard test asserts the `offset` and `results_wanted` parameters exist on `jobspy.scrape_jobs` (signature inspection only, no network), and a comment records the 1.5.0 behaviour above; the offset-vs-page arithmetic itself is asserted on the stub (call kwargs). The staging probe (R9) is the only real-LinkedIn check.

## R7. FR-008: every lock and timeout around a 60-minute LinkedIn source

Nominal LinkedIn time: 29 searches x 45 s mean + 59 pauses of 22.5 s mean + request time is about 22 + 22 = 44-46 min. Worst case with every pause at its maximum: 28 x 55 + 59 x 30 = 55 min, plus up to 8 retry pauses x 120 s = 16 min, plus request time, about 72 min (hence the 55-min guard in R5). Today's non-LinkedIn pipeline takes 19-30 min (`runs`: 1119-1778 s, 17-20 Dec), so a full cron run is about 50-90 min.

Checked, with file and value:
1. **Cron** (`crontab` on verva): `30 16 * * * flock -n /tmp/job-agent-cron.lock -c 'cd /opt/job-agent && docker compose --profile manual run --rm agent ...'`. `flock -n` only prevents an overlapping cron run (24 h apart); there is no `timeout` around the container. **No change.**
2. **`pipeline_lock` shared by cron and worker** (`core/tasks.py:89-132`, `fcntl.flock` on `data/.pipeline.lock`). The cron side waits at most `CRON_LOCK_WAIT_SECONDS = 300` (tasks.py:49) for a worker-held lock and skips if it cannot get it: unchanged by LinkedIn. The worker side waits without limit for the cron lock, and a task's deadline starts after the lock is held (`core/worker.py:80-96`), so a manual task queued behind a 90-minute cron run waits and then gets its full budget. **No change**; UX consequence: manual scrape/score tasks wait up to about 90 min on cron days (the tracker already shows "waiting for the scheduled pipeline").
3. **`TASK_TIMEOUTS["scrape"] = 3600`** (`core/tasks.py:28`). The worker's `scrape` task runs `python -m core.scrape` (`command_for`, tasks.py:64-65), the same broad scrape including LinkedIn when it is enabled and has not run today. 60 min of LinkedIn plus 20-30 min of other sources exceeds 3600 s: the worker would kill the task (`finish("failed", error="timeout")`, worker.py:143) mid-LinkedIn. **Change: raise `scrape` to 7200 s** (also `scrape_monitored` stays 2700: it excludes LinkedIn). A test pins `TASK_TIMEOUTS["scrape"] >= LINKEDIN_BUDGET_SECONDS + 3600`.
4. **Worker heartbeat** during a long task: refreshed every 15 s for the whole run (`HEARTBEAT_INTERVAL = 15.0`, worker.py:27, :112) and never fatal (`swallow_busy`); stale threshold `WORKER_HEARTBEAT_STALE_SECONDS = 60` (tasks.py:56). **No change.**
5. **API ingest path** (`core/scrape.py:196-247`): `_IngestClient` uses `httpx.Timeout(60.0, connect=15.0)` per request. The plan is fetched once at the start and the batches and events are POSTed after the fetch; no request is open during LinkedIn's waits, and the platform token is a bearer with no per-run session. The known-URL snapshot is up to 90 min old at submit time: a posting ingested meanwhile is deduplicated server side. **No change**; a test pins that no HTTP call happens inside the LinkedIn waits (the scraper is pure, Constitution VIII).
6. **Scraper-level timeouts** (`linkedin.py:51` `LISTING_TIMEOUT_SECONDS = 90` per listing call, `_linkedin_detail.py:28` `REQUEST_TIMEOUT_SECONDS = 20` per description fetch): per request, not per run. One page per call keeps the 90 s ample (jobspy had 2-3 pages plus 3-7 s delays inside it before). **No change.**
7. **Docker/compose** (`docker-compose.yml:128-146`, service `agent`): no healthcheck, `stop_grace_period` or `mem` limit; `--profile manual` run-once container. **No change.** The api/worker healthchecks do not involve the agent.
8. **Health check** (`scripts/health_check.py:29`): `DEFAULT_MAX_AGE_HOURS = 30` against the last run; a 90-min run ending 18:00 UTC is far inside it. **No change.**
9. **Tracker/API "scrape in progress" displays** use the task state, not a duration cap (checked `core/tasks.py`, `api/routers/tasks.py` grep for timeout: only `TASK_TIMEOUTS`). **No change.**

Net: one required change (item 3), one guard (R5), eight checked and unchanged.

## R8. Report fields (FR-006), both ingest paths

`LinkedInScraper.run_report` gains `requests`, `refusals`, `retries`, `pause_seconds` (float, 1 decimal), `descriptions_capped`. Three places must stay in step (051 SC parity): `_source_run_event` (`core/scrape.py:112-127`, used by both paths), `JobStorage.source_run_detail` (`core/storage.py:4990-5002`, the one-line summary used by both paths and stored as the source run's detail), and `SourceRunEvent` in `api/schemas.py:395-407` (additive fields with defaults `0`). The persisted "source run" is the detail line written by `record_source_run`; extending the line is the persistence, so there is no table or column change. The OpenAPI snapshot and generated web types change (additive): regenerate in the same commit.

## R9. Staging probe with LinkedIn on (open point 3, assumed default)

**Decision**: a test flag limits one staging run to 3 searches and 5 descriptions. Implementation: environment variable `LINKEDIN_PROBE=1` read once in `LinkedInScraper.__init__` (default off, never set in compose or prod): it slices `LINKEDIN_SEARCHES[:3]` and caps descriptions at 5. Reading an env var inside a scraper is acceptable here (it is process configuration, not DB access; Constitution VIII is about the DB and the network plan). The probe needs the PO's go (staging normally runs with LinkedIn off), and the staging DB is a throwaway; no prod write.

## R10. Assumed defaults to confirm (open points left blank by the PO)

1. Retry limits: 3 per request, 8 per run (spec recommendation).
2. Description budget 60 (spec recommendation), plus the 55-minute wall-clock guard (plan addition).
3. Staging probe: one run, 3 searches and 5 descriptions, via `LINKEDIN_PROBE=1`, only on the PO's explicit go at release.
