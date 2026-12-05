# Data model — Web triage (047)

No new table and no schema change. R1 reuses the existing user-space tables and adds one in-code value object (the transition graph).

## Entities (existing, reused)

- **Job status** (`job_tracking.status`) — the ten statuses; transitions decided by `core/`.
- **Note** (`job_tracking.notes`) — free text per `(user_id, job_id)`; mutated only by `set_note` (D2) or the status write.
- **Status history** (`status_history`) — one row per real status change; Undo **deletes** the row its action created (D4), so it stays a true log.
- **Lifecycle events** (`interactions`) — dated events (applied/interview/decision/withdrawn), unchanged.

## Transition graph (in code, `core/`)

`Transition` value object: `{status, kind, requires_date, requires_reason, label}` where
`kind ∈ {lifecycle, plain}`.

`JobStorage.allowed_next_statuses(status)` returns the ordered list for the graph in `research.md` D1. `requires_date` is true for lifecycle statuses (`applied`, `interviewing`, `offer`, `rejected`, `withdrawn`); `requires_reason` is true for `archived`. Plain moves reuse `set_status`; lifecycle moves reuse `record_lifecycle_event`.

## Feed filter (in code, `core/`)

A `FeedFilter` value object consumed by the feed query:

| field | type | matches |
|---|---|---|
| `statuses` | list[str] | `job_tracking.status` in list (D3) |
| `min_score` | int \| None | existing |
| `posted_within` | 7 \| 14 \| 30 \| None | `posted_date` (or `first_seen`) within N days |
| `work_mode` / `geo_zone` / `company_size` / `contract_type` / `country` / `sector` / `language` / `source` | list[str] | facet value in list; `"Unknown"` matches null/empty/`"unknown"` |
| `monitored_only` | bool | company is monitored by the user |

OR within a facet, AND across facets (FR-018). The query returns `{items, total, limit, offset}` with `total` the **exact** count of the filtered set (FR-020).

## Undo payload (in the status-write response)

The `PUT /v1/me/jobs/{id}/status` response carries, next to the job, a `previous` object and the id of the `status_history` row it created (for `queued`/`archived`), enabling D4.
