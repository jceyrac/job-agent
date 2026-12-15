# LinkedIn polite scraping — operations note (spec 051)

LinkedIn is a **scheduled, throttled source**. This note is the operator reference: what runs, what state it keeps, how to reset it and how to switch it back on. Design and rationale: `specs/051-linkedin-polite-scraping/`.

## What runs

- **Schedule.** The agent runs once a day (cron `30 16 * * *` UTC). LinkedIn runs in the **first pipeline run of the UTC day that reaches it**; later runs the same day print `⚠️ [LinkedIn] skipped — already ran today`. Manual runs obey the same gate.
- **Searches.** A static, curated, LinkedIn-only list: 4 terms (`product manager`, `product owner`, `head of product`, `product lead`) × 6 countries (Switzerland, France, United Kingdom, Netherlands, Germany, Austria) plus `chef de produit` in France only = **25 searches**. It is never derived from the ingestion scope or a profile (Constitution I; the code is `LINKEDIN_SEARCHES` in `core/scrapers/boards/linkedin.py`).
- **Pacing.** Random 8–20 s between searches, 2–5 s between description fetches.
- **Descriptions.** Searches are listing-only. A description page is fetched only for jobs whose URL is not in the plan's `known_urls` (LinkedIn jobs seen in the last 14 days that already have a description). At most **150** descriptions per run; the rest wait for the next run.
- **Refusals.** A refusal (HTTP 429/403, "blocked" page, auth-wall redirect) is repeated **once** after a random 20–40 s wait; a **second consecutive refusal** stops LinkedIn for the run and starts the **cooldown** (the next daily LinkedIn run is skipped, the one after runs). At most **3 repeats per run**. A timeout stops the run at once.
- **Ceiling per run.** ≤ 54 listing requests + one request per unknown job (≤ 150) + ≤ 3 repeats. Steady state is about 75 requests a day.

## State (platform config, written only by `JobStorage.record_source_run`)

| Key | Meaning |
|---|---|
| `scraper.linkedin.enabled` | The manual switch (PO). `false` = skipped exactly as before; no other state changes. |
| `scraper.linkedin.last_run_date` | UTC date LinkedIn last ran, was stopped, or was skipped for the cooldown. |
| `scraper.linkedin.cooldown` | `pending` after a stopped run; cleared by the skipped run. |
| `scraper.linkedin.last_outcome` | One line: `completed|stopped_429|skipped_cooldown <date> searches=… descriptions=… | detail`. |

Read the state on verva (read-only):

```bash
docker exec job-api python -c "import sqlite3;c=sqlite3.connect('file:/app/data/jobs.db?mode=ro',uri=True);print(c.execute(\"select key,value from config where key like 'scraper.linkedin.%'\").fetchall())"
```

## Reset (after a stop, to retry the same day or clear the cooldown)

There is no tooling; this records a dummy `skipped_cooldown` run dated in the past, which clears the cooldown and lets the next run go:

```bash
docker exec job-api python -c "from core.storage import JobStorage; from core.paths import DB_PATH; JobStorage(DB_PATH).record_source_run('linkedin','skipped_cooldown',today='2000-01-01',detail='manual reset')"
```

(Only do this deliberately: a retry the same day re-asks LinkedIn.)

## Re-enable (PO action, after the release is verified)

LinkedIn stays **off** (`scraper.linkedin.enabled=false`) after the release. Jean Claude switches it on:

```bash
docker exec job-api python -c "from core.storage import JobStorage; from core.paths import DB_PATH; JobStorage(DB_PATH).set_config('scraper.linkedin.enabled','true')"
```

Do **not** use `scripts/scraper_toggle.py all-on`: it enables every source in its list, not just LinkedIn.

The first run after re-enabling is the **catch-up run** (no LinkedIn job since 9 Dec, so many unknown jobs): up to 54 listing requests + 150 descriptions + 3 repeats, about 20 minutes. Watch it in `/var/log/job-agent/agent.log` (`[LinkedIn] …` lines) and the state keys above. Expect: no `429`; `completed` in `last_outcome`.

**Rollback** (instant): set `scraper.linkedin.enabled` back to `false` with the same one-liner and `'false'`.

**Rolling back the release itself** (spec 051, released as `e94e80d`; previous prod SHA `e1f26cf`). The new API fields and config keys are additive, so the old code runs on the new data and no DB restore is needed. On verva, as a branch reset, never a detached checkout:

```bash
cd /opt/job-agent
git reset --hard e1f26cf        # main now points at the previous release
./scripts/deploy.sh             # backup first, then rebuild and restart
```

**The next deploy after a rollback needs `main` brought back to `origin/main` first**: `git fetch origin && git merge --ff-only origin/main` (refuse anything that is not a fast-forward), then `./scripts/deploy.sh`. A plain `deploy.sh` on the reset branch would redeploy the old release.

## If it stops

`stopped_429` is the outcome name for **every** stop, including a listing timeout (and a second refused description request): it does not always mean an HTTP 429. Read the `detail` part of `last_outcome` (e.g. `listing: … timed out`, `description 3/40: HTTP 429`) to see which.

`stopped_429` in `last_outcome` means LinkedIn refused twice in a row; the cooldown applies. The block is per address and may not lift at this volume; the fallback (a proxy) is out of scope and would be a new spec.
