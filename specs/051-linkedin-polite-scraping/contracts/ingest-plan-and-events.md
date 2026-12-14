# Contract: ingest plan and events (additive, `/v1/ingest`)

Scope required: `ingest` (platform principal), unchanged. Models are `ApiModel` (`extra="forbid"`). No existing field is removed or changes meaning.

## GET /v1/ingest/plan — additions

```json
{
  "...existing fields unchanged...": "…",
  "known_urls": { "linkedin": ["https://www.linkedin.com/jobs/view/4498552513"] },
  "source_schedule": { "linkedin": { "run": false, "reason": "already_ran_today" } }
}
```

- `known_urls`: model default `{}` (an older server omits it); the current server always lists every scheduled source (`{"linkedin": []}` when nothing is known). At most 5,000 URLs per source, canonical form, newest first.
- `source_schedule`: model default `{}`; the current server always lists every scheduled source (`{"linkedin": {"run": true, "reason": null}}` by default). `reason` is `null` when `run` is `true`, otherwise `already_ran_today` or `cooling_down`.
- **Compatibility**: a client that does not know the fields ignores them (it reads the plan as a dict). A new client given a plan without them treats both as empty (`known_urls` → nothing known, `source_schedule` → run). Old client plus new server and new client plus old server both work, as required by Constitution XI.
- Parity rule: the values equal what the direct path reads with the same `JobStorage` methods (`get_known_urls`, `get_source_schedule`), asserted in the plan field-for-field test.

## POST /v1/ingest/events — new member of the union

```json
{
  "type": "source_run",
  "source": "linkedin",
  "outcome": "stopped_429",
  "searches": 9, "listings": 78, "descriptions": 4,
  "known_skipped": 70, "failed": 0, "cap_hit": false,
  "stopped_at": 9,
  "detail": "response status code 429 (blocked: use a proxy)"
}
```

- Response: `{"ok": true}` (unchanged `IngestEventResponse`).
- `422` if `source` is not a scheduled source or `outcome` is unknown; `413` above the existing 64 KB cap.
- Effect: `JobStorage.record_source_run(source, outcome, …)` writes the three config keys (see data-model.md). One structured write-log line (token id, route, resource id = source, status), never the body.
- Idempotence: replaying the same event the same day leaves the same state (`last_run_date` same, cooldown same), except `skipped_cooldown`, which clears the flag once.

## JobStorage surface (allow-list additions in `tests/test_api_guard.py`)

`get_known_urls(source, window_days=14, limit=5000) -> list[str]` (read), `get_source_schedule(source, today=None) -> dict` (read), `record_source_run(source, outcome, today=None, detail=None) -> None` (write). `today` is injectable for tests; production passes none (UTC now).

## Not changed

`POST /v1/ingest/batch`, `BatchPosting`, `IngestBatchResponse`, the `source_disabled` and `run` events, auth scopes, token tooling.
