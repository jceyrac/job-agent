# Feature Specification: LinkedIn — pause and continue on a refusal (spec 057)

**Feature Branch**: `057-linkedin-pause-continue` (worktree `/Users/jeanclaudevd/AI-Suite/job_agent-057`, from local `main` at `2729563`)
**Created**: 2026-12-20
**Status**: Draft, for the PO's review
**Scope**: the LinkedIn scraper only (`core/scrapers/boards/linkedin.py`, its detail fetcher wrapper, the LinkedIn part of the run report in `core/scrape.py` / `core/storage.py`). No change to other sources, the scorer, the API contract beyond the run report fields, or the front.
**Input**: Jean Claude, 2026-12-20: "LinkedIn needs to be fixed" → read-only diagnosis, then a realistic simulation from verva (below) → "let's write the spec for 057".
**Supersedes**: spec 051's refusal handling (FR-004 bounded retry + stop + one-run cooldown) and pacing. 051's curated list of 25 searches, the once-a-day gate, the known-URL skip and the "no description, no submit" rule (O4) stay.

## Context (measured)

**Production since spec 051 was switched back on (15 Dec 2026).** Every daily run stops at search 1–3 with HTTP 429; the next run is then skipped (cooldown); the newest LinkedIn job in the database is from **3 October 2026** (1,347 LinkedIn jobs in all). Each stopped run had already collected 20–50 listings, all discarded because the stop comes before the description step and an unknown posting without a description is not submitted (O4).

**IP hypothesis ruled out (2026-12-20, 18:50–19:05).**
- From verva: a single search returned 200 with 30 jobs. Six searches 25 s apart: 200, 200, 200, 200, **429**, 200.
- From the Mac (a different, Swiss IP): three searches 6 s apart: 200, **429**, 200.
- So LinkedIn rate-limits bursts from any address, and a 429 clears within seconds to a minute. verva is not banned. A proxy or another address would not help.

**Realistic simulation from verva (2026-12-20, 19:08–19:32, throwaway script, nothing stored).** Strategy: 9 listing searches (one page of 10 each) 35–55 s apart; then 25 description fetches 15–30 s apart; on a 429, pause 60–120 s and retry the same request, up to 4 times.

| Measure | Result |
|---|---|
| Searches | 9 / 9 |
| Listings | 90 unique, 83 with a PM title |
| Descriptions | **25 / 25** complete (2,674–8,495 characters) |
| 429s | 5 of 39 requests (13 %); **each cleared on the first retry** |
| Duration | 23 min 20 s (≈ 99 % deliberate waiting) |

**Why today's code fails where the simulation worked.** 051 pauses 8–20 s between searches and 2–5 s between descriptions, asks for 15–25 results per search (jobspy then requests 2–3 listing pages back to back with no pause), retries a refusal after only 20–40 s, and stops LinkedIn for the run at the second refusal (cap 3 per run), then skips the next day.

## User scenarios and testing

### US1 (P1): A 429 pauses the run, it does not end it
When LinkedIn refuses a request, the scraper waits 60–120 s (random) and asks again for the same thing, then carries on with the rest of the run.
- *Independent test*: stubbed LinkedIn returning 429 then 200 for a search and for a description: the run completes all searches and descriptions; the report shows 2 refusals, 2 retries and the pause time; no cooldown is set.
- Acceptance: (1) one or two refusals in a run never stop it; (2) the same request is retried at most 3 times; (3) after a 4th consecutive refusal on one request, or 8 refusals in the run, LinkedIn stops for this run (US3).

### US2 (P1): Slow, even pacing with no bursts
Each request to LinkedIn is separated from the previous one by a random pause: 35–55 s before a listing search, 15–30 s before a description. No request is ever sent back to back.
- *Independent test*: injected `sleep`/`rng`: the recorded pauses lie in the ranges and are not constant; one listing request per search call.
- Acceptance: a search asks for exactly one listing page (10 results); the Switzerland searches that need more ask for page 2 as a separate, paced search (offset 10), not inside the same call.

### US3 (P2): A real stop is rare, reported, and costs only that run
If LinkedIn keeps refusing (the limits in US1-3), the run stops LinkedIn, keeps what it has (known postings refresh `last_seen`; unknown postings with a description are submitted), and the next day's run tries again normally.
- Acceptance: no cooldown skip after a stop (the 051 one-run cooldown is removed); the report says `stopped_429` with the step and the counts.

### US4 (P1): Every run says what happened
The LinkedIn run report adds: requests sent, refusals (429/403), retries, total pause time, descriptions fetched vs. capped. It stays visible where 051 put it (pipeline output and the stored source run).
- Acceptance: the one-line summary shows these fields; the stored run carries them; a test pins the format.

## Requirements

- **FR-001 Refusal handling.** On a refusal (HTTP 429 or 403, or the jobspy "blocked" marker, as detected today), wait a random 60–120 s and retry the **same** request. At most **3 retries per request**. A request that still fails after its retries, or a run that reaches **8 refusals in total**, stops LinkedIn for this run (`stopped_429`). Timeouts keep 051's behaviour (stop at once, no repeat).
- **FR-002 No cooldown skip.** Remove the one-run cooldown that 051 sets after a stop. The once-a-day gate stays. Existing `scraper.linkedin.cooldown=pending` values are cleared or ignored on upgrade (no manual prod write needed).
- **FR-003 Pacing.** Random pause 35–55 s before each listing search after the first; 15–30 s before each description fetch after the first. Constants in the module, injected `sleep`/`rng` for tests (as today).
- **FR-004 One page per search call.** `results_wanted=10` for every search call, so jobspy sends one listing request per call. Switzerland keeps its larger reach as a second, separately paced call with `offset=10` for each Switzerland term (4 extra searches → 29 search calls per run).
- **FR-005 Description budget.** At most **60** descriptions per run (was 150), unknown postings in listing order (CTO C1: no title-based ordering; the curated searches are already PM searches); the rest is fetched on the next runs (the 10-day search window returns them again). Rationale: keeps a normal run around 30–45 min; the first runs after the long gap catch the backlog over 3–5 days.
- **FR-006 Run report.** Add `requests`, `refusals`, `retries`, `pause_seconds` and `descriptions_capped` to the LinkedIn run report and its one-line summary; persist them with the source run (additive fields only).
- **FR-007 Keep 051's rules.** Curated 25 searches (4 terms × 6 countries + "chef de produit" France), once-a-day gate, known-URL skip, unknown postings submitted only with a description (O4), same behaviour on the API path and the direct path.
- **FR-008 Pipeline time.** The LinkedIn source may take up to **60 min** in a run. Any timeout or lock around the pipeline (cron `flock`, task timeouts, the API ingest path) must allow that; the plan checks each one.

## Success criteria

- **SC-001** On prod, in the first 7 daily runs after release: ≥ 6 runs complete all 29 search calls; new LinkedIn jobs appear in the database every day.
- **SC-002** Refusal rate (refusals / requests) stays ≤ 20 % over those 7 runs. Above that, Jean Claude decides between slower pacing and fewer searches (no proxy).
- **SC-003** A normal run (after the backlog) takes ≤ 45 min for LinkedIn.
- **SC-004** Unit tests cover: retry then success, 3 retries then stop, 8 refusals in a run then stop, no cooldown after a stop, pause ranges, one page per call, the description budget, report fields.

## Assumptions

- LinkedIn's limit is per burst, not a daily quota at our volume (~100–130 requests a day). The simulation supports this but was a single run; SC-001/SC-002 are the real check.
- jobspy 1.5.0 stays pinned; `offset` and `results_wanted` behave as documented (the plan verifies `offset` on the LinkedIn guest search).
- Runs at the cron time (16:30 UTC) are fine; nobody waits for them.

## Non-goals

- Proxies, rotating addresses, headless browsers, signing in to LinkedIn.
- LinkedIn job-alert emails as a source (possible later spec).
- Changing the curated search list, other sources, scoring, the front.

## Release

Branch → tests → CI green on the exact SHA → staging on that SHA from the newest prod backup **with LinkedIn ON for one staging probe run only** (PO go required for that probe, since staging normally runs with LinkedIn off) → merge ff-only → deploy on the PO's explicit go → watch SC-001/SC-002 for 7 days and report.

## Open points (recommendation each)

1. **Retry limits (3 per request, 8 per run).** Recommend as written: the simulation never needed more than 1 retry; 8 leaves room for a bad day without hammering.
2. **Description budget 60.** Recommend 60. Higher (100) catches the backlog faster but makes a run ~60 min.
3. **Staging probe with LinkedIn on.** Recommend one probe run on staging limited to 3 searches and 5 descriptions (a test flag), so the real behaviour is checked before prod without a full 40-minute run.
