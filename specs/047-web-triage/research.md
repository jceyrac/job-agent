# Research — Web triage (047)

Resolves the design questions the spec left open (Context "Gaps" + FR-016), the Feed-filter design, and the cto review (B1–B3, S1–S7). Each entry is a decision, not a placeholder.

## D1 — Allowed next statuses per job (Gap 1)

- **Decision**: add `core/transitions.py` with the **single** graph, each edge flagged **offered** (shown in the app) or **system** (accepted by `PUT /status`, hidden from the UI). `JobStorage.allowed_next_statuses(status)` returns offered edges only, exposed as `GET /v1/me/jobs/{id}/next-statuses`. `PUT /status` accepts any graph edge. Enforcement lives in the **API layer** (a `core.transitions` check before the existing `set_status`/`record_lifecycle_event`), **not inside `set_status`** — the tracker and the pipeline call `set_status` directly and must keep working unchanged until they adopt the graph in a later spec (B1).
- **Rationale**: the graph is split today (`_LIFECYCLE_TRANSITIONS` vs an unchecked `set_status`); the web app must not re-derive any of it (Principle IV). The offered/system split lets the cv_agent and the tracker keep their write paths while the app only *shows* the human actions.
- **Alternatives considered**: (a) hard-code the graph in `web/` — rejected (Principle IV, divergence); (b) enforce inside `set_status` — rejected, breaks the tracker/pipeline writes (B1); (c) a transitions table — rejected, the graph is code.

### Graph (v2 — cto B1 + PO decisions applied)

| current | offered | system |
|---|---|---|
| `new` | `queued` (To prepare), `applied` (date), `archived` (reason) | `ready` (cv_agent), `expired` (tracker) |
| `queued` | `applied` (date), `archived` (reason), `new` (Back to feed) | `ready`, `expired` |
| `ready` | `applied` (date), `archived` (reason), `queued` | `ready` (same-status no-op), `expired` |
| `applied` | `interviewing`, `offer`, `rejected`, `withdrawn` (dates), `archived` | — |
| `interviewing` | `offer`, `rejected`, `withdrawn` (dates), `archived` | — |
| `offer` | `rejected`, `withdrawn` (dates), `archived` | — |
| `rejected` | `new` (re-open), `archived` | — |
| `withdrawn` | `new` (re-open), `archived` | — |
| `archived` | `new` (un-archive) | — |
| `expired` | `new` (re-open), `archived` | — |

PO decisions: keep the re-open edges (`rejected`/`withdrawn`/`expired` → `new`) and `offer` → `archived`; lifecycle moves are **not** undoable in R1. Lifecycle rows map to `record_lifecycle_event` (date required); plain rows map to `set_status` (archive carries the reason note).

**Idempotency (S1 / FR-014)**: a repeated `PUT` to the *current* status is a **200 no-op** (no history row), not a graph refusal; same-status system edges (`ready → ready`) are the same no-op. The front also disables an action while its request is pending.

**cv_agent guard test (B1)**: an approve run (`→ ready`) and a skip (`→ archived`) through the API both pass after the change — the system edges must not regress the agent.

## D2 — Note-only save (Gap 2)

- **Decision**: `JobStorage.set_note(job_id, note)` in `core/` (UPDATE `job_tracking.notes` only — no status write, no `status_history` row, no `_auto_log_status_interaction`), exposed as `PUT /v1/me/jobs/{id}/note` (`write:me`, body `{note}`).
- **Rationale**: FR-009 requires saving a note without changing status and without a history entry; `set_status(notes=…)` couples them.
- **Alternatives considered**: (a) reuse `set_status` with the same status — rejected (writes history + interaction log); (b) a generic `PATCH` — rejected, too broad.

## D3 — Listing several statuses at once (Gap 3)

- **Decision**: extend `GET /v1/me/feed` so `status` accepts **multiple** values (`?status=queued&status=ready`, comma form accepted), matching any.
- **Rationale**: the Applications tab (US3) lists a bucket's union server-side; a single `status` can't.
- **Alternatives considered**: (a) per-bucket endpoint — rejected (duplicates paging/count); (b) client-side merge — rejected (wrong order/counts).

## D4 — Undo without extra history rows (E3 lesson, cto B3)

- **Decision**: Undo is a **server-side revert of one specific action**, scoped to the one-tap plain moves (`queued`, `archived`). The write returns `undo = {history_id, interaction_id | null, previous: {status, notes}}`; `POST /v1/me/jobs/{id}/undo` sends it back. In **one transaction** the server verifies (i) `history_id` is the job's latest `status_history` row, (ii) its `status` equals the job's current status, and (iii) `previous.status` matches the row before it (or "no row" ↔ `new`); it then deletes **both** the `status_history` row and the `interactions` row, and restores `status`, `notes` and `changed_at`. Any mismatch → `409`, nothing changes. Undo is accepted for **at most 10 minutes** (the UI shows it ~5 s). The API write log keeps the audit trail of both calls.
- **Rationale**: this is the E3 lesson made whole — a completed archive-then-undo leaves `status_history`, `interactions` and `job_tracking` **byte-identical** to before (the action's history *and* interaction rows are removed, no new ones added), so the month-end batch and reports don't accumulate phantom transitions. No schema change (no `undone` column).
- **Alternatives considered**: (a) client re-`set_status` — rejected (E3 bug: extra rows); (b) `undone_at` soft-delete — rejected (migration, XI); (c) full journal — overkill.
- **Test (B3)**: archive → undo leaves `status_history`, `interactions` and `job_tracking` byte-identical to before (row counts and values).
- **Scope note**: lifecycle moves (`applied`…`withdrawn`) are **not** undoable in R1 (PO) — a mistake is fixed by editing events in R1b or in Streamlit.

## D5 — Does R1 need its own flag? (FR-016)

- **Decision**: yes — a sub-flag `web_actions_enabled` (config key, default `off`, read per-request). It gates the **write UI** in `web/` (action bar, swipe, note editor, undo); the read-only Feed/filter/Applications/job-page stay usable. The API write endpoints are **not** flag-gated.
- **Rationale (corrected, S5)**: the **tracker** doesn't call the API write endpoints — it uses `JobStorage` directly; the **cv_agent** does call them. Not flag-gating the API keeps the cv_agent working, so the conclusion holds, for the agent's sake. Rolling back only the actions (keep the read-only Feed) is finer-grained than `web_front_enabled` off. Default-off preserves XI.
- **Alternatives considered**: (a) reuse `web_front_enabled` — rejected (too coarse); (b) gate the API writes — rejected (breaks the cv_agent).

## D6 — Feed filters (Story 6, FR-017–FR-022)

- **Decision**: filtering is **server-side**. Extend `GET /v1/me/feed` with facets, OR-within / AND-across (FR-018):
  - `posted_within` ∈ `{7, 14, 30}` (or `any`), computed from `posted_date` — **parse defensively, fall back to `first_seen`** when unparseable, with a test over the real formats in the DB (S6).
  - multi-value facets: `work_mode`, `geo_zone`, `country` (=`company_country`), `company_size`, `sector` (=`industry_sector`), `language` (=`language_required`), `contract_type`, `source`.
  - `monitored_only` (boolean) — **jobs with `monitored_company_id` set** (the careers pages the pipeline watches), which the Feed already returns (S4, PO confirmed).
  - `status` (multi, D3) and `min_score` (existing) combine.
- **Performance (S7)**: today `/feed` loads every row (`get_all_for_tracker`) then filters in Python on each page. Measure on prod-sized data; if the first page exceeds ~300 ms on verva, push the filter into SQL. The plan ships the Python filter with a measured SQL fallback threshold.
- **Alternatives considered**: (a) client-side filter — rejected (FR-020 whole-set + exact count); (b) a `q=` DSL — rejected, over-engineered.

## D7 — Filter values endpoint ("Unknown" included)

- **Decision**: `GET /v1/me/feed/facets` returns, for each facet, the **distinct values present in the data with counts**, plus `"Unknown"` for null/empty/`"unknown"`. Labels match the Feed badges.
- **Count semantics (S2)**: facet counts are scoped to the **same `status` and `min_score` as the Feed** (not the whole catalogue, which would count archived/applied), and use **standard counts** — each facet counted with the *other* active filters applied, so a value that matches 0 shows 0. Cheap on ~2,200 rows.
- **Rationale**: FR-019 requires values that exist (with "Unknown"); the UI must not hard-code a drifting list.
- **Alternatives considered**: (a) hard-code in `web/` — rejected; (b) first-page derive — rejected (incomplete).

## D8 — Filter state persistence (FR-021)

- **Decision**: active filters live in the **URL query string**; the Feed reads them on mount and writes them on change (replace, not push). The job page's back link preserves them.
- **Rationale**: FR-021 wants filters to survive reload/share/back without a DB key.
- **Alternatives considered**: (a) `localStorage` — rejected (not shareable); (b) a DB key — rejected (not a link).
