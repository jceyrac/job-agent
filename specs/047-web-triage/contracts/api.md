# API contracts — Web triage (047)

All under `/v1/me`, identity scopes unchanged (`read:me`, `write:me`). Payloads mirror `JobStorage` field-for-field (`extra="forbid"`), as in spec 042.

## Read — allowed next statuses (D1)

`GET /v1/me/jobs/{id}/next-statuses` (`read:me`)

```json
{
  "current_status": "new",
  "allowed": [
    {"status": "queued",   "kind": "plain",    "requires_date": false, "requires_reason": false, "label": "To prepare"},
    {"status": "applied",  "kind": "lifecycle","requires_date": true,  "requires_reason": false, "label": "Applied"},
    {"status": "archived", "kind": "plain",    "requires_date": false, "requires_reason": true,  "label": "Archive"}
  ]
}
```

404 when the job is unknown. The list is the server's decision; the UI renders it verbatim (FR-005).

## Write — status (existing endpoint, now graph-enforced)

`PUT /v1/me/jobs/{id}/status` (`write:me`) — body `{status, occurred_at?, notes?}` unchanged. It now enforces the full graph (plain rows included). For `queued`/`archived` it additionally returns the undo payload:

```json
{
  "job": { "id": "…", "status": "archived", "notes": "…", "…": "…" },
  "undo": { "previous": {"status": "new", "notes": "…"}, "history_id": 123 }
}
```

## Write — undo (D4)

`POST /v1/me/jobs/{id}/undo` (`write:me`) — body `{history_id}` (the id from the write response). Restores the previous status/note and **deletes** `status_history` row `history_id` if it is still the latest; else `409` ("job changed elsewhere"). Returns the restored job.

## Write — note-only (D2)

`PUT /v1/me/jobs/{id}/note` (`write:me`) — body `{note}`. Updates `job_tracking.notes` only (no status change, no history row). Returns the job.

## Read — Feed (D3 + D6)

`GET /v1/me/feed` (`read:me`) — extends the existing params:

- `status` repeated or comma-separated (multi, D3).
- `min_score` (existing).
- `posted_within` ∈ `7|14|30`.
- `work_mode`, `geo_zone`, `country`, `company_size`, `sector`, `language`, `contract_type`, `source` — each repeated or comma-separated; the literal `unknown` selects unknown-valued jobs.
- `monitored_only` ∈ `true|false`.
- `limit`/`offset` (existing).

Response unchanged (`FeedEnvelope`), with `total` the exact filtered count.

## Read — filter facets (D7)

`GET /v1/me/feed/facets` (`read:me`)

```json
{
  "facets": {
    "work_mode":   {"values": [{"value": "remote", "label": "Remote", "count": 812},
                               {"value": "unknown", "label": "Unknown", "count": 41}]},
    "geo_zone":    { "values": [ … ] },
    "country":     { "values": [ … ] },
    "company_size":{ "values": [ … ] },
    "sector":      { "values": [ … ] },
    "language":    { "values": [ … ] },
    "contract_type":{ "values": [ … ] },
    "source":      { "values": [ … ] }
  }
}
```

`count` is the number of jobs with that value across the **currently unscoped** Feed (the facet counts are independent of the other selected facets, matching the standard filter-sheet behaviour; the final count comes from `/feed`). `unknown` is always present when any job has an unknown/null value for the facet.
