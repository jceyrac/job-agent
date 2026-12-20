# Contract: `POST /v1/ingest/events` with `type = "source_run"` (additive change)

Scope `ingest`, platform principal; unchanged route, auth and 64 KB body cap.

Request body (new fields in bold, all optional, defaults shown; an old orchestrator that omits them stays valid):

```
{ "type": "source_run", "source": "linkedin",
  "outcome": "completed" | "stopped_429" | "skipped_cooldown",   // skipped_cooldown: still accepted, no longer emitted
  "searches": 0, "listings": 0, "descriptions": 0, "known_skipped": 0, "failed": 0,
  "cap_hit": false, "stopped_at": null, "detail": null,
  "requests": 0, "refusals": 0, "retries": 0, "pause_seconds": 0.0, "descriptions_capped": 0 }
```

Effect (unchanged mechanism): `record_source_run(source, outcome, detail=source_run_detail(body))`. Differences from 051: `stopped_429` no longer sets a cooldown; the detail line carries the five new fields.

`GET /v1/ingest/plan` is unchanged (`known_urls.linkedin`, `scheduled.linkedin.{run, reason}`). `reason` may no longer be `"cooling_down"`; clients must already treat `reason` as an open string.

Compatibility: the OpenAPI snapshot (`api/openapi.json`) and the generated web types change additively; `npm run check:api` must show no drift after regeneration.
