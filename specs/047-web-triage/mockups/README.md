# Mockups — 047 Web triage (R1)

**Approved by Jean Claude (PO), 2026-12-05.** Unblocks T028 → Phase 2+ (UI).

Source of truth: Claude Design canvas "job_agent — simplified screens (spec 046)", row "R1 — Triage (spec 047)", version `1796495361-8a28`.
https://claude.ai/artifact/3dDbxXVd2BxeZgoy2YR7BB

| Artboard | Covers |
|---|---|
| `R1-Filters` | Filter sheet: toggle chips with counts, "Unknown" in every facet, Clear all + "Show N jobs" (US6, FR-017–FR-022). Country, sector, contract type, source, monitored-only follow the same chip pattern. |
| `R1-Feed-filtered` | Filter button with active count, removable active-filter chips, job count, half-swiped row (Archive), Undo bar above the nav (US1, US5, US6). |
| `R1-Archive` | Archive-reason sheet: six single-choice reasons + optional note (FR-001). |
| `R1-Job-tracked` | Job on the to-prepare list: status pill, editable note, read-only timeline, action bar from `next-statuses` (Mark applied · Archive · ⋯ Back to feed) (US2, US4, FR-005, FR-008). |
| `R1-Date` | Mark-applied date sheet: Today / Yesterday / Pick a date, no future dates, confirm button repeats the date (FR-006). |

The `new`-job action bar (Archive · To prepare) and the Applications tabs come from the approved 046 mockups (`specs/046-web-foundation/mockups/README.md`).

Implementation notes:
- Build from the Quiet Cockpit tokens; accent text and icons use `accent-fg` (C-1 lesson). The Undo action on the dark bar uses `accent-fg` dark (`#A5B4FC`).
- Actions shown are exactly what `GET /next-statuses` returns; the mockup labels are examples.
- New design-system components to add: `FilterSheet` / `FilterChip`, `ReasonPicker`, `DateSheet`, `UndoBar`.
