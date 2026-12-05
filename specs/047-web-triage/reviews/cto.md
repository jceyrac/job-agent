# cto review — 047 plan (`c7f71f2`), 2026-12-05

**Verdict: CHANGES REQUESTED** — three blocking items, all in the write path. The read side (filters, facets, Applications buckets, note-only save) is sound.

Verified against source on `047-web-triage`: `core/storage.py` `set_status` (L2657), `status_history` schema (L321), `_auto_log_status_interaction` (L4812), `core/cv_agent/api_client.py`, `core/cv_agent/nodes.py`, `tracker_views/job_helpers.py`.

## Blocking

**B1 — Enforcing the graph on `PUT /status` breaks the cv_agent.** The cv_agent writes through this endpoint: `ready` on approval (`nodes.py:805`) and `archived` at the analysis gate (`nodes.py:461`). The v1 graph has **no edge into `ready`**, so every approved CV would get a 4xx in prod. It also lacks `→ expired` (the tracker's Expire button, `job_helpers.py:331`) and `queued → new` (un-queue).
Fix:
- One graph in `core/`, each edge flagged **offered** (shown in the app) or **system** (accepted, not shown). `next-statuses` returns offered edges only; `PUT /status` accepts any edge of the graph.
- Add system edges `new|queued|ready → ready` (cv_agent; same-status stays a no-op) and `new|queued|ready → expired`. Add offered edges `queued → new` ("Back to feed") and `ready → queued`.
- Enforce in the API (calling the `core/` graph), **not inside `set_status`**: the tracker and the pipeline call `set_status` directly and must keep working unchanged until they adopt the graph in a later spec.
- Test: a cv_agent approve run (`→ ready`) and a skip (`→ archived`) through the API both pass after the change.

**B2 — The `PUT /status` response shape change is breaking.** Wrapping the job in `{job, undo}` breaks `core/cv_agent/api_client.py` and the generated web types (v1 contract). Make it additive: keep the `JobPrepare` body and add an optional `undo` field (`null` for non-undoable moves).

**B3 — Undo can't restore what it promises.** `status_history` stores only the new `status` — no previous status, no note — and a plain status change also writes an interaction row (`_auto_log_status_interaction`). Deleting the history row alone leaves that interaction behind (E3 noise) and loses the previous note.
Fix:
- The write returns `undo = {history_id, interaction_id|null, previous: {status, notes}}`. The client sends it back to `POST /undo`.
- In one transaction the server checks: `history_id` is the job's latest `status_history` row, its `status` equals the job's current status, and `previous.status` matches the row before it (or "no row" ↔ `new`). Then it deletes both rows and restores status, note and `changed_at`. Any mismatch → 409, nothing changes.
- Undo accepted for 10 minutes at most (the UI shows it for ~5 s). The API write log keeps the audit trail of both calls.
- Test: archive → undo leaves `status_history`, `interactions` and `job_tracking` byte-identical to before (row counts and values).

## Should fix

- **S1 — Idempotency (FR-014) isn't covered.** A repeated `PUT` to the current status must return 200 as a no-op (no history row), not a graph refusal. The front also disables an action while its request is pending.
- **S2 — Facet counts.** "Counted on the unscoped Feed" would count archived and applied jobs too. Scope facets to the same `status` and `min_score` as the Feed. Prefer standard counts: each facet counted with the *other* active filters applied, so a value with 0 matches shows 0. Cheap on ~2,200 rows.
- **S3 — Keep the frozen file's diff small.** Put the graph and `FeedFilter` in new modules (`core/transitions.py`, `core/feed_filter.py`). `core/storage.py` only gains `set_note`, the undo transaction and the filtered query it calls.
- **S4 — Define "monitored companies only".** Proposal: jobs with `monitored_company_id` set (the careers pages the pipeline watches), which the Feed already returns. PO to confirm; the alternative is "companies I follow" in user space.
- **S5 — Correct D5's rationale.** The tracker doesn't use the API write endpoints; it calls `JobStorage` directly. The cv_agent does. The conclusion (don't flag-gate the API writes) still holds, for the cv_agent's sake.
- **S6 — `posted_date` formats vary across sources.** Parse defensively; fall back to `first_seen` when unparseable. Add a test with the real formats in the DB.
- **S7 — SC-007 performance.** Today `/feed` loads every row (`get_all_for_tracker`) then filters in Python, on each infinite-scroll page. Measure on prod-sized data; if the first page exceeds ~300 ms on verva, push the filter into SQL.

## For the PO (product calls in the graph)
- `rejected` / `withdrawn` / `expired` → `new` (re-open): keep? Recommendation: yes.
- `offer` → `archived` without a decision event: keep? Recommendation: yes, for offers you just let lapse.
- Lifecycle moves (applied…withdrawn) are not undoable in R1; a mistake is fixed by editing events in R1b, or in Streamlit until then.

## Fine as is
- D2 note-only save, D3 multi-status feed, D5 `web_actions_enabled` (default off), D7 facets endpoint, D8 filters in the URL.
- No schema change, no new scope, no new dependency.

**Next:** fix B1–B3 and S1–S7 in the plan docs, then `/speckit-tasks`, then the evals gate.
