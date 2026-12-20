# Data model: LinkedIn pause and continue (spec 057)

No table, column or config-key addition. Everything below is a change to in-memory report fields, an event body and a one-line detail string.

## LinkedIn run report (`LinkedInScraper.run_report`, a dict)

051 fields stay: `outcome` ("completed" | "stopped_429"), `searches`, `listings`, `descriptions`, `known_skipped`, `failed`, `no_id`, `cap_hit`, `stopped_at`, `detail`.

New (all default 0; additive):
- `requests` (int): every request attempt sent to LinkedIn: listing calls and description fetches, retries included.
- `refusals` (int): attempts refused (429, 403 or the jobspy "blocked" marker).
- `retries` (int): repeats of a refused request (0 to 3 per request, 0 to 7 per run: the 8th refusal stops the run).
- `pause_seconds` (float, 1 decimal): sum of every injected pause (search, description, retry).
- `descriptions_capped` (int): unknown postings left unfetched this run (60-per-run budget or the 55-minute guard). `cap_hit` stays and equals `descriptions_capped > 0`.

State machine of one request: `attempt -> ok | failed | timeout | refused`; `refused` with retries left -> pause 60-120 s -> `attempt` again (same arguments); `refused` with none left, or the run's 8th refusal -> stop (`stopped_429`); `timeout` -> stop at once. `failed` (an unexpected exception) drops that item and the run goes on (unchanged from 051).

## Search list entry

`LINKEDIN_SEARCHES`: tuple of `(term, country, offset)`; 25 curated entries at `offset=0` and 4 `(term, "Switzerland", 10)` entries: 29 calls. Key for de-duplication: lower-cased `(term, country, offset)`.

## Source run event (`SourceRunEvent`, API) and detail line

`SourceRunEvent` gains `requests: int = 0`, `refusals: int = 0`, `retries: int = 0`, `pause_seconds: float = 0.0`, `descriptions_capped: int = 0`. `outcome` literal unchanged (`skipped_cooldown` stays valid, never emitted). The stored source-run detail line (`JobStorage.source_run_detail`) becomes, for example:

`searches=29 listings=183 descriptions=60 known_skipped=96 failed=1 requests=93 refusals=4 retries=4 pause_seconds=2410.5 descriptions_capped=22`, then ` stopped_at=<n>` and ` cap_hit` as today when they apply, then ` | <detail up to 200 chars>`.

## Config keys

- `scraper.linkedin.last_run_date` (once-a-day gate): unchanged, still written on `completed` and `stopped_429`.
- `scraper.linkedin.cooldown`: no longer read or written by `stopped_429`; `completed` deletes a leftover value; any existing `pending` is ignored. No prod write.
- `scraper.linkedin.enabled`: untouched (the PO's switch).

## Constants (module `core/scrapers/boards/linkedin.py` unless noted)

`SEARCH_PAUSE=(35,55)`, `DETAIL_PAUSE=(15,30)`, `RETRY_PAUSE=(60,120)`, `MAX_RETRIES_PER_REQUEST=3`, `MAX_REFUSALS_PER_RUN=8`, `RESULTS_PER_CALL=10`, `MAX_DESCRIPTIONS_PER_RUN=60`, `LINKEDIN_BUDGET_SECONDS=3300`, `LISTING_TIMEOUT_SECONDS=90` (unchanged); `core/tasks.py`: `TASK_TIMEOUTS["scrape"]=7200`.
