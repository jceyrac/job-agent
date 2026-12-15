# Data model: LinkedIn polite scraping

No table, column or index is added. All new state is `config` rows or derived reads.

## Platform state (config keys, platform principal)

| Key | Values | Written by | Meaning |
|---|---|---|---|
| `scraper.linkedin.last_run_date` | `YYYY-MM-DD` (UTC, writer's clock) | `record_source_run` | Last day LinkedIn ran, was stopped by a refusal, or was skipped for cooldown. |
| `scraper.linkedin.cooldown` | `pending` or absent | `record_source_run` | Set on `stopped_429`; cleared on `skipped_cooldown`. |
| `scraper.linkedin.last_outcome` | one line, e.g. `stopped_429 2026-12-15 at search 9/25` | `record_source_run` | Run report line, read by humans and the log. |
| `scraper.linkedin.enabled` | existing | PO / `source_disabled` | Manual switch, unchanged and independent. |

State machine (per UTC day, evaluated by `get_source_schedule`):

```
enabled=false                          -> not scheduled (existing "disabled — skipped")
last_run_date == today                 -> run=false, reason=already_ran_today
cooldown == pending                    -> run=false, reason=cooling_down   (event: skipped_cooldown clears it, sets last_run_date=today)
otherwise                              -> run=true
after run: completed                   -> last_run_date=today
           stopped_429                 -> last_run_date=today, cooldown=pending
```

Validation: `last_run_date` must parse as an ISO date, otherwise treated as absent (run allowed, warning logged). `source_run.source` must be a scheduled source (`linkedin` only for now) or the event is rejected with 422.

## Plan additions (read model, `GET /v1/ingest/plan`)

| Field | Type | Default | Content |
|---|---|---|---|
| `known_urls` | `dict[str, list[str]]` | `{}` | `{"linkedin": [canonical URL, …]}`: LinkedIn rows seen in the last 14 days with a non-empty description, newest first, cap 5,000. |
| `source_schedule` | `dict[str, SourceSchedule]` | `{}` | `{"linkedin": {"run": bool, "reason": "already_ran_today" \| "cooling_down" \| null}}`. Only scheduled sources appear; a missing entry means "run". |

Both are built from `JobStorage` reads, never SQL in `api/`. Both paths call the same methods.

## Event addition (write model, `POST /v1/ingest/events`)

`SourceRunEvent`: `type="source_run"`, `source: str`, `outcome: "completed" | "stopped_429" | "skipped_cooldown"`, `searches: int`, `listings: int`, `descriptions: int`, `known_skipped: int`, `failed: int`, `cap_hit: bool`, `stopped_at: int | None` (1-based search index), `detail: str | None` (≤ 200 chars). Counts are for the report only; the state transition depends on `outcome` alone.

## Scraper run report (in-process, not persisted by the scraper)

`LinkedInScraper.run_report`: `{outcome, searches, listings, descriptions, known_skipped, failed, cap_hit, stopped_at, detail}`. Same pattern as `auto_disabled_reason`: the orchestrator reads it after `fetch()` and forwards it.

## Static LinkedIn search list (code, versioned in git)

25 pairs: terms `product manager`, `product owner`, `head of product`, `product lead` × countries `Switzerland`, `France`, `United Kingdom`, `Netherlands`, `Germany`, `Austria`; plus (`chef de produit`, `France`). Results wanted: 25 for Switzerland, 15 otherwise (unchanged).
