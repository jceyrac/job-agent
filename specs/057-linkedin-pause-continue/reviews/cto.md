# CTO review — spec 057 plan (`00b02fd`), 2026-12-20

**Reviewer**: cto (Claude, orchestrator chat)
**Verdict**: **APPROVED with C1–C5.** The plan is grounded in the real code (line refs checked against `linkedin.py`), keeps 051's good parts, and the FR-008 lock/timeout sweep is exactly what was needed: the 3600 s worker scrape timeout would have killed the run.

## Decisions on the flagged points

- **C1 — Drop the PM-first ordering (R-3).** Every curated search term is already a PM term; in the 2026-12-20 simulation 83 of 90 listings had a PM title. Ordering buys almost nothing and adds a title pattern inside a scraper, which is the kind of exception the constitution tries to avoid. Use listing order (the search order already puts Switzerland first). Remove `_PM_TITLE` from T009/T010; keep the budget of 60, `descriptions_capped` and `cap_hit`.
- **C2 — Probe as a constructor argument (R-6).** No environment read in the production scraper. `LinkedInScraper(..., probe=True)` slices to 3 searches and 5 descriptions; only a small staging runner (e.g. `scripts/linkedin_probe.py`, run with `docker compose exec` on staging) sets it. Test: the default is off and nothing in `docker-compose.yml`, `scripts/staging.sh` or `scripts/deploy.sh` sets it.
- **C3 — `TASK_TIMEOUTS["scrape"] = 7200` accepted (R-5).** In practice the once-a-day gate means a manual scrape after the nightly run skips LinkedIn, so the long case is rare. Note the trade-off in `docs/infrastructure.md` as planned.
- **C4 — Refusal counting is explicit.** `refusals` counts every refused response, including those of repeats; `retries` counts repeats sent. The stop rules are: a request refused 4 times (1 + 3 repeats), or the 8th refused response in the run. Pin both with tests, plus the edge case where the 8th refusal arrives on a repeat.
- **C5 — No double-add of a partial listing.** Today a refused search adds any partial DataFrame before stopping. With repeats, add only the final successful result of a search (or the last partial one if the run stops on it). Test: 429-with-partial then 200 adds each posting once.

## Agreed as planned

- Cooldown removal with no prod write (stale `cooldown=pending` ignored, cleared on the next `completed`); `skipped_cooldown` kept in the enum, never emitted.
- 55-minute wall-clock guard on the description phase.
- Additive `SourceRunEvent` fields with defaults; OpenAPI and web types regenerated in the same commit.
- jobspy 1.5.0 pinned; signature guard only (Mac venv 1.1.82 differs; tests stub the library). Suggest aligning the Mac venv to 1.5.0 when convenient (outside this spec).
