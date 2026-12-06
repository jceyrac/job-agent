# evals — 047 gate, loop 1 (`5c2a877`), 2026-12-05: **FAIL — fix E1–E4, then re-run**

Checked: spec FR-001–FR-022 and SC-001–SC-007 against `tasks.md`; cto B1–B3 / S1–S7 against `research.md`, `data-model.md`, `contracts/api.md`; source facts in `core/storage.py` (`set_status` L2657, `_STATUS_INTERACTION_MAP` L4805, `LEFT JOIN job_tracking` reads).

cto fixes carried into the docs: B1 ✅ (offered/system edges, API-layer enforcement, T003), B2 ✅ (additive `undo` field), S1–S7 ✅. B3 is only half carried (see E3).

## Blocking

**E1 — FR-016 has no task.** `web_actions_enabled` (D5) appears in the plan but nowhere in `tasks.md`: no config key, no read, no gating of the action bar, swipe, note editor and Undo, no off/on check. It's the rollback path (Principle XI). Add a Phase 1 task (config + exposure to the front) and a check in T021 (off → read-only app, on → actions, < 1 min, no redeploy).

**E2 — "Test-first" covers 3 of 9 foundational pieces.** Only the graph, Undo and the cv_agent path have tests. Add failing tests before T005–T009 for:
- `FeedFilter`: OR within a facet, AND across, `unknown` selects null/empty/`"unknown"`, unset facet keeps unknowns (FR-018, FR-019, Principle IX), `posted_within` with real `posted_date` formats and the `first_seen` fallback (S6).
- `/feed`: multi-`status`, exact `total` under filters (FR-020); `/feed/facets`: scoped to status/min_score, standard counts, `unknown` present (S2).
- `PUT /note`: note changes, status unchanged, **no** `status_history` and **no** `interactions` row (FR-009).
- `GET /next-statuses`: offered edges only, system edges hidden, 404 unknown job (FR-005).
- `PUT /status`: same-status is a 200 no-op with no history row (S1/FR-014); a disallowed edge is refused with nothing written (FR-007).

**E3 — Undo contract still can't restore the note, and misses the commonest case.**
- `contracts/api.md` has the client send only `{history_id, interaction_id}`. The server has no record of the previous note (`status_history` stores only the new status), so it can't restore it. Per cto B3 the body must echo `previous: {status, notes}`, and the server checks it against the row before `history_id`.
- Most `new` jobs have **no `job_tracking` row** at all (603 rows for 1,433 jobs in the local DB). Archiving one creates the row; Undo must **delete** it, not set it to `new`, or `job_tracking` isn't byte-identical. Add this case to T002, alongside "job already had a row with a note".
- Note: `queued` and `archived` are not in `_STATUS_INTERACTION_MAP`, so `interaction_id` is always `null` for undoable moves today. Keep the field (harmless), and T002 asserts that no interaction row appears.

**E4 — FR-008 has no task.** The job page must show the current status, the note and the lifecycle events with dates (read-only). R0's job page shows none of these. Add a US2 task (or fold into T013) and check the API already returns events on `GET /jobs/{id}`.

## Should fix

- **F1 — Write logging (FR-013).** T008 must call `log_write` on the new writes (`/undo`, `/note`), like `/status`.
- **F2 — Double taps (FR-014).** T011/T018: disable the action while its request is pending; the server no-op (S1) is the safety net, not the UI.
- **F3 — Front tests.** Vitest for the filter URL codec (round-trip, unknown values, clear-all) and for the Undo flow (payload echoed, 409 message shown).
- **F4 — Release tasks.** Add: staging run with the flag on (quickstart + Lighthouse on the new screens); prod deploy with `web_actions_enabled` **off**; DoD; then flip on. Prod deploy also waits for the release-B nightly check (2026-12-06 07:00 UTC) to be green.
- **F5 — Mockups.** The filter sheet, archive-reason picker, date sheet and Undo bar are new screens. Team rule: mockups need PO approval. **Phase 1 (backend) may start once E1–E4 are fixed; Phase 2+ (UI) starts after the PO approves those mockups.**

## Coverage after fixes (expected)
FR-001–003 T011–T012 · FR-004 T002/T012 · FR-005 T001/E2/T011 · FR-006 T013 · FR-007 E2/T011 · FR-008 E4 · FR-009 E2/T017 · FR-010 T014 · FR-011 T018 · FR-012 T021 parity · FR-013 F1 · FR-014 S1/F2 · FR-015 T019 · FR-016 E1 · FR-017–022 E2/T015–T016 · SC-001/002 PO check after release · SC-003 T021 · SC-004 T002 · SC-005 T019 · SC-006 T021 · SC-007 T021.

---
## Loop 2 (`e7c1827`), 2026-12-05: **PASS → Phase 1 (T001–T013) may start**

E1 → T013 + T029 ✅ · E2 → T004–T006 ✅ · E3 → contracts/data-model + T002 both cases ✅ · E4 → T018 ✅ · F1 T011 ✅ · F2 T016/T025 ✅ · F3 T014/T021 ✅ · F4 T029 ✅ · F5 T028 ✅. Every FR and SC now maps to a task (task IDs above are loop-1 numbering).

One fix to make while implementing T009/T010 (not a re-gate):
- **"Did a `job_tracking` row exist before?" can't be inferred from `previous`.** A `new` job can already have a row with no history (e.g. a note saved with `PUT /note`, which creates the row without a status change). Record it explicitly: the write adds `previous.had_row: bool`, the undo deletes the row only when it's `false`. T002 adds a third case: note saved on a `new` job → archive → undo keeps the row and the note.

T028 mockups: drafted on the design canvas 2026-12-05 (five R1 artboards, version `1796495361-8a28`), **awaiting PO approval**. Phase 2+ (UI) waits on it. Prod deploy also waits for the release-B nightly check (2026-12-06 07:00 UTC).

## US1 on staging (`8552a03`), 2026-12-05: **PO visual pass OK**
Jean Claude checked on the iPhone: open job → To prepare / Archive, reason sheet, back to the Feed with the job gone, Undo restores it, queue leaves the Feed. Open item before release: cto I1b (`history_id` required on undo).

## Final gate before release, staging `619119c`, 2026-12-06: **PASS → T029 may run**
- cto I1–I8, I1b, D1 fixed and re-reviewed; ux-lead X1–X3, X5 and v3 done. 896 pytest, 18 vitest, lint/typecheck/build green. Principle-IV guard test in place (T027).
- Release-B nightly prerequisite met: 2026-12-06 07:25 UTC run succeeded (371 scraped, 7 scored), plus 11:23 and 16:21 runs.
- **SC-005, measured by evals 2026-12-06** (Lighthouse 12.6.0, headless Brave on the Mac, staging, accessibility only): `/`, `/applications` and a job page, each mobile/desktop × light/dark = **12 runs, all 100, zero failing audits**. Limit: Lighthouse loads pages, not opened sheets; the filter sheet, reason sheet and date sheet are covered by the 44 px rule and the PO's check, not by an audit. T026's report said "already in place" without a measurement; this run is the measurement.
- **T028:** R1 mockups approved 2026-12-05; filter v2 → v3 after the PO's check on 2026-12-06. The PO's phone check of v3 counts as its approval. **PO phone check 2026-12-06: v3 + note + swipe approved.**
- **T029 conditions:** merge to `main` only after that check; deploy prod with `web_actions_enabled` **off**; DoD (nightly, tracker smoke, parity, FELFEL/Lausanne, flag off/on < 1 min); then the PO switches it on. No prod smoke write except through the API with Undo (E3 lesson).
