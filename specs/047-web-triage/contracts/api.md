# API contracts — Web triage (047)

All under `/v1/me`, identity scopes unchanged (`read:me`, `write:me`). Payloads mirror `JobStorage` field-for-field (`extra="forbid"`).

## Read — allowed next statuses (D1)

`GET /v1/me/jobs/{id}/next-statuses` (`read:me`)

Returns **offered** edges only (system edges are hidden):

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

404 when the job is unknown. The UI renders the list verbatim (FR-005).

## Write — status (existing endpoint, graph-enforced in the API, additive response)

`PUT /v1/me/jobs/{id}/status` (`write:me`) — body `{status, occurred_at?, notes?}` unchanged. The API layer checks the `core.transitions` graph (system + offered edges both accepted). **Idempotent (S1)**: a `PUT` to the current status is a `200` no-op with no history row.

The response **keeps the `JobPrepare` body** and adds an optional `undo` field (B2 — not a wrapper):

```json
{
  "id": "…", "title": "…", "status": "archived", "notes": "…",
  "undo": { "history_id": 123, "interaction_id": 9, "previous": {"status": "new", "notes": "…"} }
}
```

`undo` is `null` for non-undoable moves (lifecycle statuses). Existing `JobPrepare` consumers (the cv_agent client, the generated web types) are unaffected.

## Write — undo (D4)

`POST /v1/me/jobs/{id}/undo` (`write:me`) — body echoes the write response's `undo` object, **including `previous: {status, notes, had_row}`** so the server can restore the note and know whether the `job_tracking` row pre-existed (E3/loop-2):

```json
{ "history_id": 123, "interaction_id": null, "previous": {"status": "new", "notes": "…", "had_row": false} }
```

In one transaction the server verifies `history_id` is still the latest `status_history` row, its `status` equals the current status, and `previous.status` matches the row before it (or "no row" ↔ `new`); it deletes the `status_history` + `interactions` rows, restores `status`/`notes`/`changed_at`, and **deletes the `job_tracking` row when `had_row` is `false`** (when `true` it restores the row). Mismatch or >10 minutes old → `409` ("job changed elsewhere"), nothing changes. Returns the restored job.

## Write — note-only (D2)

`PUT /v1/me/jobs/{id}/note` (`write:me`) — body `{note}`. Updates `job_tracking.notes` only (no status change, no history row, no interaction row). Returns the job.

## Read — Feed (D3 + D6)

`GET /v1/me/feed` (`read:me`) — extends the existing params:

- `status` repeated or comma-separated (multi, D3).
- `min_score` (existing).
- `posted_within` ∈ `7|14|30` (parsed defensively, fallback `first_seen`).
- `work_mode`, `geo_zone`, `country`, `company_size`, `sector`, `language`, `contract_type`, `source` — each repeated or comma-separated; the literal `unknown` selects unknown-valued jobs.
- `monitored_only` ∈ `true|false` — `monitored_company_id` is set.
- `limit`/`offset` (existing).

Response unchanged (`FeedEnvelope`), with `total` the exact filtered count.

## Read — filter facets (D7)

`GET /v1/me/feed/facets` (`read:me`)

Facet counts are scoped to the Feed's `status`/`min_score` and use standard counts (each facet counted with the *other* active filters applied — a value matching 0 shows 0):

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

`unknown` is always present when any job has an unknown/null value for the facet.
