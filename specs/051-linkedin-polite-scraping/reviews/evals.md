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

## T033 — post-implementation evals (`72dc823`, branch `051-linkedin-polite-scraping`), 2026-12-14: **FAIL, one must-fix (E1), then PASS without re-gate**

Read: the full diff `main...051` (33 files): `linkedin.py`, `_linkedin_detail.py`, `_jobspy_helpers.py`, `core/scrape.py`, `core/storage.py`, `api/routers/ingest.py`, `api/schemas.py`, the test list, the CI change. Reported: ruff clean, 1040 passed / 8 skipped locally, the 9 contract tests green against jobspy 1.5.0.

What holds:
- FR coverage matches the gate mapping. Static 25-search list, pacing bounds, listing-only searches, unknown-only descriptions, cap 150, bounded retry (cap 3, shared across listing and descriptions), traceback on unexpected errors: each has a named test.
- cto C1 (e2e through the real payload builder and `POST /v1/ingest/batch`) and C2 (request budget) are present. The O1 guard runs in CI now that the workflow installs the pin, a good catch outside the touch list.
- Both ingest paths gate, skip and report the same way. The plan change is additive and an old plan reads as "run, nothing known".
- Verdicts come from the recorded HTTP status, not from warning text (403/429 → refusal, auth-wall redirect → refusal).
- Deviations 1–4 accepted. Deviation 1 is right whatever E1's fix: an unknown posting without a description stays out of the batch.

### E1 — must fix: jobs stored with an empty `description` stay "unknown" forever
- `get_known_urls` counts a job as known only when `jobs.description` is non-empty.
- The upsert (`_upsert_job_raw`) fills an empty `description_md` on conflict (b983abe) but never touches `description`.
- So a LinkedIn job stored without a description (the throttled weeks produced many) gets its description fetched every day while it stays listed (up to 10 days). `description_md` fills on the first fetch, `description` stays empty, the job stays unknown, and it is fetched again. That spends requests and the 150 cap on jobs we already described, the exact waste 051 removes. The scorer also keeps seeing an empty `description`.
- Fix: in the upsert, `description = COALESCE(NULLIF(jobs.description, ''), excluded.description)`, mirroring the `description_md` rule. It only fills empty values, so other sources are unaffected.
- Test (RED first): a stored LinkedIn row with empty `description`, re-ingested with a description through both paths → `description` is filled and the URL appears in `get_known_urls`.
- Report, read-only on a copy of the prod DB, never the live file: how many LinkedIn rows seen in the last 14 days have an empty `description`. This sizes the first day after re-enable.

### Small items (no re-gate)
- **M1 — Outcome name.** A listing timeout is recorded as `stopped_429`. Behaviour is right (stop, cooldown). Say it in `docs/linkedin-polite-scraping.md`: "stopped_429 also covers timeouts; read `detail`".
- **M2 — Timeout asymmetry.** A listing timeout stops at once; a description timeout is a refusal and gets one repeat. Correct (the detail GET is synchronous, nothing is left running), but write it in the module docstring so it isn't "fixed" later.
- **M3 — Cap order.** The cap takes unknown jobs in search order (term by term), so on a heavy day "head of product", "product lead" and "chef de produit" go last. Add `cap_hit` days to the T038 7-day report; if it trips more than once, reorder country-first or round-robin.
- **M4 — Silent drop.** Unknown postings whose URL has no job id are dropped without a count. Add them to the run line (`no_id N`).

### Next
E1 + M1–M4 on the 051 branch, CI green on the exact SHA, then T034 onward (staging, T036 merge approval by the PO). LinkedIn stays paused until T038.
