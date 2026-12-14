# evals — 051 gate (`0dfc484`), 2026-12-14: **PASS → `/speckit-implement` may start (T001–T003, then stop at the O1 go/no-go)**

Checked: FR-001–FR-014 and SC-001–SC-007 against `tasks.md`; cto conditions C1–C4 (`reviews/cto.md`).

- Every FR maps to a task: FR-001/002 T012–T014 · FR-003 T014/T019 · FR-004 T022/T025 · FR-005/006 T005/T008/T024/T026 · FR-007/008 T009–T011/T015–T020 · FR-009 T023 · FR-010 T027–T028 · FR-011 T030 · FR-012 T021 · FR-013 T005 · FR-014 throughout.
- Test-first is respected: RED tasks precede each implementation and are committed with the task that turns them green.
- cto conditions: C1 → T016 (real payload builder → API → DB), C2 → T023 (request budget), C3 done (crontab), C4 → T038 (PO re-enables). The O1 guard (T018) pins the private jobspy call.
- Stops are in the right places: T003 (O1 decision), T033 (post-implementation evals), T036 (merge approval).

## Small additions (no re-gate)
- **A1 — SC-001 and SC-002 need a follow-up after release.** Add to T038: a report after 7 daily LinkedIn runs (any 429s, retries, cooldowns) and after 14 days (new LinkedIn jobs per day vs the November range). These are the success criteria; without a task they won't be checked.
- **A2 — Prerequisite on prod.** The 050 `description_md` fix (`b983abe`) must be deployed and verified on prod before 051's release, so C1's end-to-end behaviour matches production. Check it in T037's pre-deploy step.
- **A3 — Health-check margin with one run a day.** The latest-full-run threshold is 26 h and a run takes up to ~63 min, so a slow run plus a delayed check can raise a false alarm. Raise it to 30 h (outside 051, small change).
- **A4 — Stale user-facing text.** `tracker_views/task_progress.py:116` still says the pipeline runs at 07:00, 11:00, 16:00. Update to "the daily pipeline (16:30 UTC)" (outside 051, small change).
