# Implementation Plan: Web triage — act on jobs from the phone (R1)

**Branch**: `047-web-triage` | **Date**: 2026-12-05 | **Spec**: `specs/047-web-triage/spec.md`

**Input**: Feature specification from `/specs/047-web-triage/spec.md`

## Summary

R1 makes the R0 app *actionable*. It adds, on top of the read-only Feed + job page:

- **Actions** — archive (reason required) or "To prepare" (`queued`) from the job page (US1) and from the Feed via swipe (US5), each with a 5-second Undo.
- **Application tracking** — `applied`/`interviewing`/`offer`/`rejected`/`withdrawn` with dates, from a list of **allowed next statuses** that the server decides (US2).
- **Applications tab** — four stage buckets (To prepare · Sent · In process · Closed) with counts (US3).
- **Notes** — save a note without touching status or history (US4).
- **Feed filter sheet** — server-side facets (posted-within, work mode, zone, country, size, sector, language, contract, source, monitored-only) with exact counts and URL-persisted state (US6, FR-017–FR-022). Text search is R1b.

The business rules — the status-transition graph (with **offered** vs **system** edges) and the filter query — live in `core/` as new modules (`core/transitions.py`, `core/feed_filter.py`); `web/` holds none (Principle IV). The graph is enforced in the **API layer**, not inside `set_status`, so the tracker and the pipeline keep their direct `JobStorage` calls unchanged. The API gains read endpoints (next-statuses, filter facets) and one new write (`PUT /v1/me/jobs/{id}/note`); the status/event writes are the existing spec-042 endpoints, now graph-driven with an additive, non-breaking `undo` field. Streamlit stays a full peer (FR-012).

## Technical Context

**Language/Version**: Python 3.11 (`core/`, `api/`); TypeScript 5.6 + React 18 (`web/`).

**Primary Dependencies**: FastAPI + pydantic (`api/`); React + Vite + react-router + lucide (`web/`). **No new dependency.**

**Storage**: SQLite via `JobStorage` only. **No schema migration** — the ten statuses, `job_tracking.notes`, `status_history` and the lifecycle events already exist.

**Testing**: pytest (`core`/`api`, incl. the transition-graph + filter guards) + Vitest (`web`). The parity fingerprint and FELFEL/Lausanne cases stay green.

**Target Platform**: iPhone (Safari, Tailscale) + desktop; Docker compose on verva.

**Project Type**: web app + FastAPI backend in the existing monorepo (`core/` + `api/` + `web/`).

**Performance Goals**: SC-007 — first page of any filter < 2 s on the phone; filtering is server-side over ~2,200 `new` jobs.

**Constraints**: writes go through `core/` (no transition/filter rule in `web/`); the Origin check already guards writes; tailnet-only; identity scopes unchanged (`read:me`, `write:me`).

**Scale/Scope**: single user; 10 statuses; ~9 filter facets; 4 Applications buckets; 1 new write endpoint.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **IV (deterministic structure)** — PASS. The transition graph and the filter query are deterministic, in `core/`. `web/` renders the server-provided "allowed next statuses" and filter facets; a guard test asserts `web/` holds no transition/filter business rule that duplicates `core/`.
- **V (surgical)** — PASS. Additive endpoints + two small `core/` modules (`transitions.py`, `feed_filter.py`). `core/storage.py` gains only `set_note`, the undo transaction, and the filtered feed query — the frozen file's diff stays minimal (S3).
- **VII (least privilege)** — PASS. No new scope; writes remain `write:me`, reads `read:me`. Filter/next-statuses/facets endpoints are reads.
- **IX (scoring optional / unknown values)** — PASS. Unscored jobs are acted on like any other; filters expose "Unknown" and never silently drop unknown values when the facet is unset.
- **X (user space)** — PASS. Status/notes/history are already keyed by `user_id`; the graph and filters are user-space views, no catalogue mutation.
- **XI (flag, rollback, DoD)** — PASS. `web_actions_enabled` sub-flag (default **off**) gates the write UI; `web_front_enabled` still gates serving. No schema change. DoD: nightly cron, tracker smoke, parity, FELFEL/Lausanne.
- **I, II, III, VI, VIII** — not directly implicated (no ingestion/LLM/scraper change).

## Project Structure

### Documentation (this feature)

```text
specs/047-web-triage/
├── plan.md              # This file
├── research.md          # Phase 0 — design decisions (gaps, Undo, flag, filters)
├── data-model.md        # Phase 1 — transition graph, facets, note/undo model
├── contracts/api.md     # Phase 1 — endpoint contracts
├── quickstart.md        # Phase 1 — runnable validation
└── tasks.md             # Phase 2 (speckit-tasks, not this command)
```

### Source Code (repository root)

```text
core/
├── transitions.py       # + the transition graph (offered/system edges), is_allowed()
├── feed_filter.py       # + FeedFilter value object + facet computation
├── storage.py           # + set_note(), the undo transaction, the filtered feed query
└── (unchanged elsewhere)

api/
├── routers/me.py        # + GET /jobs/{id}/next-statuses, PUT /jobs/{id}/note,
│                        #   extend GET /feed (multi-status + facets), GET /feed/facets
├── schemas.py           # + NextStatuses, NoteUpdate, facet params/models
└── (unchanged elsewhere)

web/
├── src/
│   ├── features/feed/   # + FilterSheet, swipe actions, Undo toast, URL state (FR-021)
│   ├── features/job/    # + ActionBar, date sheet, archive-reason picker, note editor
│   ├── features/applications/  # four buckets + counts
│   ├── components/      # + ActionBar, UndoToast (design-system names)
│   └── lib/             # + typed endpoints (regenerated), filter URL codec
└── (unchanged elsewhere)

tests/
├── test_storage.py      # + transition graph, set_note (no history row), feed filter
├── test_me_api.py       # + next-statuses, note, multi-status feed, facets
└── (unchanged elsewhere)
```

**Structure Decision**: no new top-level tree — the feature spans the existing `core/` (rules), `api/` (contracts) and `web/` (UI), following the monorepo layout that 046 established.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| `core/storage.py` is on the frozen list | `set_note`, the undo transaction and the filtered feed query must live in `core/` so the API and the tracker share one source of truth (Principle IV) | Keeping them in `api/`/`web/` would duplicate logic and let clients diverge; the graph and `FeedFilter` live in new modules to keep `storage.py`'s diff small |
| New `web_actions_enabled` sub-flag (on top of `web_front_enabled`) | Lets the PO switch off R1 writes while keeping the read-only Feed useful, without a redeploy | Reusing `web_front_enabled` alone would kill the whole front (read + write) to roll back only the actions |
