# evals — 058 post-implementation gate (T027), 2026-12-21

**Reviewer**: evals (Claude, orchestrator chat) · **Branch head**: `1b4a9a6` (code at `3aad0e1`; CI green: tests on `1b4a9a6`, tests and web on `3aad0e1`)
**Verdict**: **PASS** — proceed to T028 (release candidate) and T029 (staging rehearsal, E1), then the PO's check (E2). No blocker.

## Checked against the code

- **C2 bookkeeping in the same transaction**: `_record_batch_item(conn, …)` is called inside `record_lifecycle_event` and `record_checked_mark` with the same connection when `batch_id` is set; `test_a_failure_after_the_event_write_leaves_no_change_event_or_item` pins it.
- **Undo**: `BATCH_UNDO_WINDOW_SECONDS = 3600`; refuses an already undone batch, a batch that is not the newest, and one older than the window; a job changed since the batch raises "changed since" and is skipped while the rest is restored (`test_undo_skips_a_job_changed_elsewhere_and_restores_the_rest`); 20-job mixed batch restored exactly (`test_undo_of_a_20_job_mixed_batch_restores_every_job_exactly`); status-unchanged items handled.
- **C4 `checked` leak**: every `interactions` reader in `core/storage.py` used by companies, contacts, dashboard and report counts filters `type != 'checked'` (8 queries); the Streamlit views read through these methods; `test_checked_marks_do_not_leak_into_any_interactions_reader` covers them.
- **Outcomes, dates, skips**: mapping test per outcome, No reply keeps extra notes, No change writes only a checked mark, per-row override, plain skip reasons, invalid batches write nothing, scopes and user isolation (`test_api_batch_never_touches_another_users_job`, `tests/test_isolation.py`).
- **Interview details**: stored, validated (interview events only), editable; old rows read back empty; migration idempotent (C6 storage side).
- **Tracking read**: filters, dates and sort tested; `/v1/me/applications` untouched (C1).
- **Web**: pure models tested (filter state, batch request, event draft, row model); To prepare ordering pinned (`applicationsOrder.test.ts`, C5); shared `useSheet` for focus trap and Escape.

## Notes

- **N1 Fidelity to the boards** cannot be checked from code alone: the PO compares staging with the approved boards at E2 (phone and desktop), including the desktop table + side panel.
- **N2 Migration rehearsal (C6/E1)**: on staging from the newest prod backup, storage init then drift audit must PASS before the batch rehearsal; report ids and counts only.
- **N3 UI wording**: the batch Undo and the single-job undo must read differently (evals note); check at E2.
