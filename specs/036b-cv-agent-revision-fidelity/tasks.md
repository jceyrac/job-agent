# Tasks: CV agent — Phase 1b (US9 "Select, don't write")

**Input**: `specs/036b-cv-agent-revision-fidelity/` (spec.md §US9, plan.md)
**Scope**: **Phase 1b only** — US9. Phase 1 is shipped as-is; US5 / `jd_echo` are superseded by US9;
US7 / US8 / FR-008 remain Phase 3.

**Format**: `[ID] [P?] [Story] Description`

**Test-first rule**: each story starts with its seeded regression test, confirmed **failing on the
current code** before the fix.

---

## Setup

- [X] T001 Read spec.md §US9, plan.md and the current `core/cv_agent/` sources (`nodes.py`, `lint.py`, `lint_config.py`, `review.py`, `renderer.py`, `state.py`) to confirm integration points.

## US9-1 / US9-2 — deterministic selection + assembly (`select.py`)

- [X] T002 [P] [US9] Write the regression test in `tests/test_cv_agent_select.py`: `select_cv(master, requirements, fit_analysis)` returns roles in master order (current role first), every role title/date/sub, bullet, competency group and education line an **exact master string**, bullets capped 5 (current) / 4 / 4 / 2 (older), 4–6 competency groups, and is deterministic. Confirm it **fails** (`select.py` does not exist).
- [X] T003 [US9] Implement `core/cv_agent/select.py`: `select_cv(...)` — score each master/optional item by stem overlap (reuse `_stem` / `_tokenize` from `lint.py`) with `requirements.ats_keywords` + `critical_requirements`; ties keep master order (Q14); apply the caps (Q15); assemble `cv_content`.
- [X] T004 [US9] Add a scoring unit test: a bullet overlapping a keyword scores above a non-matching one (seed with a Jobgether keyword), and an `optional_bullet`/`optional_role`/`optional_education` is included only when it scores in.

## US9-3 — tailor_cv writes title + profile only

- [X] T005 [P] [US9] Write the regression test: `tailor_cv` output's `roles`/`competencies`/`education`/`languages`/`interests` equal `select_cv`'s verbatim; only `title` and `profile` are LLM-written. Confirm it **fails**.
- [X] T006 [US9] Rewrite `tailor_cv` in `core/cv_agent/nodes.py`: call `select_cv` for the factual sections; prompt the LLM for `title` + `profile` only (its sole material is the selected items); merge into `cv_content`. Revision mode (US1) now regenerates title/profile only (factual sections come from the selection).

## US9-4 — `verbatim_from_master` invariant

- [X] T007 [P] [US9] Write the regression test: `verbatim_from_master` fails on a bullet/competency/role-line that is not an exact master string and passes on a verbatim CV. Confirm it **fails**.
- [X] T008 [US9] Implement `verbatim_from_master` in `core/cv_agent/lint.py` and add it to `run_lint`; **do not** add it to `RETRYABLE_LINT_IDS` (hard fail — a fail is a code bug, never a revision).

## US9-6 — notes map to (de)selection

- [X] T009 [P] [US9] Write the regression test: `remove "X"` where X is inside a selected bullet deselects that bullet; `add "X"` selects a master/optional item containing X, else `unverified`; a note on title/profile still routes to the title/profile revision path. Confirm it **fails**.
- [X] T010 [US9] Wire note → (de)selection in `core/cv_agent/nodes.py` (and `select.py` where the selection state lives); keep the US1 revision path for title/profile notes.

## US9-7 — review.json `selection`

- [X] T011 [US9] Emit the `selection` block in `core/cv_agent/review.py` — per role: included bullets with their scores, and the excluded ones — and keep `review.json` ≤ 20 KB (SC-004).

## Polish & validation

- [ ] T012 Run `ruff check .` + full `pytest tests/`, then the SC-009 Jobgether replay (`--auto`), SC-001 Hivemind, and one fresh posting per quickstart.md; Jean rates the result ship / small patch / rewrite.

---

## Dependencies & Execution Order

- **US9-1/US9-2 (T002–T004)** is foundational: `tailor_cv` (T006), `verbatim_from_master` (T008) and notes→selection (T010) all depend on `select_cv`.
- **US9-4 (T007–T008)** and **US9-6 (T009–T010)** are independent of each other, both depend on `select_cv`.
- **US9-7 (T011)** depends on `select_cv` returning selection metadata.
- **Polish (T012)** last.

## Definition of done

Phase 1b ships whole: **SC-009** (Jobgether) + **SC-001** (Hivemind) + one fresh posting all pass,
plus `ruff check .` and full `pytest` green.
