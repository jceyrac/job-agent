# Data model — Web triage (047)

No new table and no schema change. R1 reuses the existing user-space tables and adds two in-code value objects (`transitions.py`, `feed_filter.py`).

## Entities (existing, reused)

- **Job status** (`job_tracking.status`) — the ten statuses; transitions decided by `core/`.
- **Note** (`job_tracking.notes`) — free text per `(user_id, job_id)`; mutated only by `set_note` (D2) or the status write.
- **Status history** (`status_history`) — one row per real status change; Undo **deletes** the row its action created (D4), so it stays a true log.
- **Interactions** (`interactions`) — includes the status-change interaction rows (`_auto_log_status_interaction`); Undo deletes the one its action created.
- **Lifecycle events** (`interactions`) — dated events (applied/interview/decision/withdrawn), unchanged.

## Transition graph (in code, `core/transitions.py`)

`Transition` value object: `{status, kind, offered, requires_date, requires_reason, label}` where
`kind ∈ {lifecycle, plain}`, `offered ∈ {true, false}` (system edges are `offered=false`).

`JobStorage.allowed_next_statuses(status)` returns **offered** edges only (the UI list). `core.transitions.is_allowed(current, target)` returns true for **any** graph edge (the `PUT /status` guard). `requires_date` is true for lifecycle statuses; `requires_reason` is true for `archived`. The graph is the v2 table in `research.md` D1 (with system edges `new|queued|ready → ready` and `→ expired`, offered `queued → new` and `ready → queued`, and the kept re-open edges).

## Feed filter (in code, `core/feed_filter.py`)

A `FeedFilter` value object consumed by the feed query:

| field | type | matches |
|---|---|---|
| `statuses` | list[str] | `job_tracking.status` in list (D3) |
| `min_score` | int \| None | existing |
| `posted_within` | 7 \| 14 \| 30 \| None | `posted_date` parsed defensively, fallback `first_seen` (S6) |
| `work_mode` / `geo_zone` / `company_size` / `contract_type` / `country` / `sector` / `language` / `source` | list[str] | facet value in list; `"Unknown"` matches null/empty/`"unknown"` |
| `monitored_only` | bool | `monitored_company_id` is set (S4) |

OR within a facet, AND across facets (FR-018). The query returns `{items, total, limit, offset}` with `total` the **exact** filtered count (FR-020). Facet counts (D7) are scoped to the same `status`/`min_score` and use standard counts (S2).

## Undo payload (in the status-write response)

`PUT /v1/me/jobs/{id}/status` keeps its `JobPrepare` body and adds an optional `undo` field (B2):

```json
{ "id": "…", "status": "archived", "…": "…",
  "undo": { "history_id": 123, "interaction_id": null, "previous": {"status": "new", "notes": "…", "had_row": false} } }
```

`undo` is `null` for non-undoable moves. `previous` carries the exact prior `status`/`notes` and **`had_row`** — whether a `job_tracking` row existed before the write (a `new` job can already have a row with no history, e.g. a note saved via `PUT /note`). `interaction_id` is `null` for undoable moves today (`queued`/`archived` aren't in `_STATUS_INTERACTION_MAP`) — kept for symmetry. `POST /undo` restores state and deletes the `status_history` + `interactions` rows in one transaction, and **deletes the `job_tracking` row only when `had_row` is `false`**; when `true` it restores the row's `status`/`notes` (loop-2 fix, D4).
