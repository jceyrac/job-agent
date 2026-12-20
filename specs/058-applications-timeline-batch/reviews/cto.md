# CTO review — spec 058 plan (`318bdeb`), 2026-12-20

**Reviewer**: cto (Claude, orchestrator chat)
**Verdict**: **APPROVED with C1–C6.** Grounded in the real write path (`record_lifecycle_event`, the transition table, date validation, `reconcile_lifecycle_status`); all API changes additive; the deviation on FR-004 is right and the spec text is now aligned.

## Decisions

- **C1 — Tracking endpoint accepted.** `GET /v1/me/applications/tracking` instead of filtering `/v1/me/applications`: the 054 list is CV-run based and misses jobs marked applied without a prepared CV. Spec FR-004 updated by the reviewer to say so.
- **C2 — Batch bookkeeping in the same transaction as each job's change (R-2: reject the simple form).** A job updated without an undo record breaks SC-002 (exact Undo), and the plan's own alternative is small: pass a `batch_id` (or a bookkeeping callback) through `record_lifecycle_event` so the status change, the event and the `status_batch_items` row commit together. Test: a failure injected after the event write leaves neither the change nor the item.
- **C3 — Undo window 60 minutes, newest non-undone batch only: accepted**, pending the PO's confirmation. Keep the per-item conflict rule: a job changed after the batch is skipped and reported, never overwritten.
- **C4 — `checked` must stay invisible outside the application timeline and the tracking filter.** Readers of `interactions` beyond `get_lifecycle_events` (company and contact interaction lists, company "last contact", dashboard and report counts, Streamlit `tracker_views/company_detail.py` / `contact_detail.py` / `reports.py`) must exclude it. Extend T024 to assert each of them, not only the lifecycle reader.
- **C5 — Tabs To prepare / Sent / Closed accepted** (approved boards). The 054 ordering in To prepare (Needs you, Preparing, Ready) and the tab counts must be unchanged for To prepare; a test pins it.
- **C6 — Migration path.** New columns and tables are added in `core.storage.SCHEMA` and its migration, so `core/schema_drift.py` sees them; staging built from the newest prod backup is the migration rehearsal (storage init, drift audit PASS) before the deploy go. Rollback: the columns and tables are unused by the previous SHA.

## Agreed as planned

- Batch limit 100 jobs; one transaction per job; per-job result updated / skipped with reason; batch id in the response.
- `interview_type` / `interview_round` nullable, allowed on `interview` events only, 422 otherwise.
- Dates: required, no future, not before the application date (existing rules reused).
- One `status_history` row per changed job (no extra noise for skipped or `checked` items).
