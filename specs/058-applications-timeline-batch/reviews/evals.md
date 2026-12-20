# Evals gate — spec 058 (spec, plan, tasks at `318bdeb`), 2026-12-20

**Reviewer**: evals (Claude, orchestrator chat)
**Verdict**: **PASS with E1–E3**, once CTO C1–C6 are folded into `plan.md` and `tasks.md`. PO confirmation needed on the undo window (bottom).

## Traceability

| Requirement | Covered by |
|---|---|
| FR-001 timeline editing (web) | timeline list + event sheet tasks, web model tests |
| FR-002 interview type and round | columns, 422 on non-interview events, API tests |
| FR-003 status follows the timeline | existing rule + the new delete test |
| FR-004 tracking endpoint and filters (C1) | tracking read tests (filters, sort, applied without CV) |
| FR-005 filter sheet | web filter-state → query tests, chips, Show N |
| FR-006 batch | batch endpoint tests (≤ 100, per-job transaction + bookkeeping, C2) |
| FR-007 undo | 20-job exact restore, conflict skip, newest only, 409 after 60 min or twice, 404 foreign |
| FR-008 outcomes mapping | one test per outcome, including No reply and No change |
| FR-009 dates | required, no future, not before applied |
| FR-010 accessibility | focus trap, Escape, labelled native controls, 44 px |
| SC-004 no regression | Feed and 054 tests unchanged; To prepare ordering pinned (C5) |

## Conditions

- **E1 — Rehearse on a copy of real data.** Staging from the newest prod backup: storage init and drift audit PASS (C6); then one batch of at least 10 real-looking jobs (No reply with two per-row dates), check statuses and timelines, Undo, and compare each job with its pre-batch state (status, notes, changed_at, events). Report ids and counts only.
- **E2 — The PO times the routine.** On staging, the PO runs his month-end routine on the desktop and on the phone (SC-001: under 5 minutes for about 20 jobs on desktop). His go for merge depends on it.
- **E3 — `checked` leak test (C4)** runs against every reader listed in the CTO review, including the Streamlit views, since Streamlit stays live until step 10.

## Notes

- The skip reasons shown to the PO must be plain words ("already rejected", "date before the application date"), not API codes.
- Keep the batch Undo distinct from the single-job undo (600 s) in the UI text, so the PO knows which one he is using.

## PO confirmation needed

- Undo window: 60 minutes, newest batch only (recommendation: confirm).
