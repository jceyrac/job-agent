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

---
# Implementation review — Phase 1 + US1 (`2715f63`, `a55a06d`), 2026-12-05: **CHANGES REQUESTED**

Good: `core/transitions.py` matches the agreed graph (offered/system, cv_agent edges, reopen, `offer → archived`); enforcement sits in the API, `set_status` is untouched; `PUT /status` stays `JobPrepare` + optional `undo` (subclass); `set_note` adds no history; `had_row` is in; writes are logged; actions are hidden when `web_actions_enabled` is off.

## Blocking

**I1 — Undo trusts the client.** `undo_status_change` uses `previous.status`, `previous.notes` and `had_row` as sent, and only checks that `history_id` is the latest row. A crafted body can set any status without going through the graph (e.g. `offer` with no lifecycle event), or delete a tracking row that has history. Fix, in the same transaction:
- `previous.status` must equal the status of the `status_history` row just before `history_id` for this job, or `new` when there is none.
- `had_row: false` is only accepted when there is no earlier `status_history` row for the job.
- Refuse with 409 when the `history_id` row is older than **10 minutes** (`changed_at`). The contract promises this; it isn't implemented.
- Tests: forged `previous.status`, forged `had_row`, an 11-minute-old row → 409, nothing changed.

**I2 — Undo isn't byte-identical.** On restore, `changed_at` is set to now, and T002 doesn't check `changed_at`. The Applications lists sort by it, so an undone archive jumps to the top. Add `previous.changed_at` to the payload (from `get_undo_context`) and restore it; T002 compares the whole `job_tracking` row including `changed_at`.

**I3 — Lifecycle buttons break before US2.** `ActionBar` renders every non-archive transition as a one-tap button, so on a `new`/`queued` job "Applied" calls `PUT /status` without a date → 422. Until the date sheet (T019) lands, hide transitions with `requires_date`. Decide archive vs other actions from `requires_reason`, not from the status name (Principle IV).

**I4 — Errors aren't shown (FR-007).** `act()` has no `catch`: a refused or failed write leaves the button re-enabled and says nothing. Show a plain message ("Couldn't archive — try again" / the server's refusal).

**I5 — After archive/queue the user stays on the job page (FR-003, approved mockup).** The spec and the `R1-Feed-filtered` mockup: return to the Feed at the same scroll position, the job gone, the Undo bar shown there. Today the toast lives on `JobPage`. Move the Undo state to the Feed (route state or a small store), remove the job from the loaded list, and restore it on Undo.

## Should fix
- **I6 — `set_note` bumps `changed_at`** on an existing row, so editing a note reorders Applications and changes "status changed" dates. Leave `changed_at` alone on note-only saves (set it only when the row is created).
- **I7 — Match the approved mockup:** "To prepare" is the primary button, Archive secondary; the reason picker is a bottom sheet with a single-choice list and Cancel/Archive, not inline chips in the bar.
- **I8 — UndoToast timer** resets whenever the parent passes a new `onClose`; keep it stable (`useCallback`) so the bar really closes after 5 s. Disable Undo while its request is pending.
- **I9 — Known limit, accepted:** the cv_agent can no longer move an `archived` or `expired` job to `ready` (no edge). That's consistent with the graph; it only matters if a CV is generated for an archived job, which the PO would un-archive first.

**Next:** fix I1–I8, then deploy to **staging** with `web_actions_enabled` on for the PO's visual pass of US1. Then US2 onward.

## Re-review `9c9830b`, 2026-12-05: I2–I8 ✅, I1 one hole left
- I1/I2 checks are right (previous status vs the row before, `had_row`, 10 min, `changed_at` restored; timestamps are UTC so the age check is sound).
- **I1b (blocking, small) — `history_id: null` skips every check.** `undo_status_change` wraps all verification in `if history_id is not None:` and then restores `previous` regardless. A body with `history_id: null` sets any status. Make `history_id` required (`UndoRequest.history_id: int`, and a `ValueError` in core when missing). Test: `history_id: null` → 422/409, nothing changed.
- Nit: the Feed keeps the "Couldn't undo" message until reload; clear it after a few seconds or on the next action.

## Prod release `24c130b`, 2026-12-06: **flag stays off — schema drift blocks Undo**
Claude Code's DoD found that prod `status_history.id` is a plain `INT` column (all ids `NULL`), while `SCHEMA` declares `INTEGER PRIMARY KEY AUTOINCREMENT`. `CREATE TABLE IF NOT EXISTS` never fixes an existing table, so on prod `set_status_with_undo` returns `history_id: null` and every Undo is refused. Good call to stop rather than patch around it.

What worries me more than the bug: **staging didn't reproduce it.** `staging.sh` copies a prod backup, yet Undo worked there. So either the backup isn't a byte copy of the live file (e.g. rebuilt from a dump or through `_init_db`), or staging runs a migration prod didn't. Until that's explained, a green staging proves less than we thought.

**PO decision 2026-12-06: postponed.** Spec number 048 is already taken; the fix gets the next free number when scheduled. The staging question is checked as part of that spec.

Next (small spec **— schema drift fix**, before Undo can work on prod):
1. **Explain the staging gap** and make staging a byte copy of the live DB file (SQLite backup API or `cp` of a consistent snapshot, no rebuild).
2. **Drift audit:** compare `sqlite_master.sql` and `PRAGMA table_info` for every table on a prod snapshot vs a fresh `_init_db` DB. List every difference, not just `status_history` (watch `interactions.id`, which the event PATCH/DELETE endpoints rely on).
3. **Migration** for each drifted table: rebuild with the declared schema, ids assigned in `rowid` order (keeps chronology), indexes recreated, one transaction, recorded in `migrations`, idempotent. Backup first. Rehearse on staging (byte copy), then prod. Row counts and every non-id column identical before/after (test + script output). Not during the month-end freeze.
4. **Guard:** a startup or CI check that fails loudly when a live table's schema differs from `SCHEMA` (no more silent drift).
5. **Test rows:** the 2 rows from today's smoke on `ca464521db4d626d8178` and the 2 from the release-A smoke (E3, 2026-12-04) are test artefacts. With real ids they can be deleted precisely, as a separate listed step after the migration, if the PO agrees.
6. Then the R1 DoD write test again (write → Undo through the API, rows byte-identical), and the PO switches `web_actions_enabled` on.

Interim: nothing else on prod depends on `status_history.id` (`UndoPayload.history_id` is nullable, so the cv_agent's archive still gets a 200). R0 and the read-only R1 screens are fine with the flag off.

## Review `766727e` + US2 `3925c57`, 2026-12-05: I1b ✅, US2 OK with one fix
- **D1 (should fix) — "today" is the UTC date.** `todayISO()` in `ActionBar.tsx` uses `toISOString()`. In Lausanne between midnight and 01:00 (02:00 in summer) that's yesterday: the date sheet defaults to the wrong day and its `max` blocks the real today. Use the device's local date (`getFullYear/getMonth/getDate`). The server's future-date check (`storage.py:2887`) stays the real guard. Vitest: at 00:30 local, default = local today.
