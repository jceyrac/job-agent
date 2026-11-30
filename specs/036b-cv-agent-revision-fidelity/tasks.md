# Tasks: CV agent revision fidelity — Phase 1

**Input**: `specs/036b-cv-agent-revision-fidelity/` (spec.md, plan.md, data-model.md, quickstart.md)
**Scope**: **Phase 1 of the spec's Delivery Phases only** — US3, US1, US2, US4b, US4 + US4c, and the
US6-4/US6-5 warnings (not the budget split). `jd_echo` / US5 / US6 budget split are Phase 2;
US7 / US8 / FR-008 are Phase 3.

**Format**: `[ID] [P?] [Story] Description`

**Test-first rule**: each story begins with its seeded regression test, written against the
Jobgether / Hivemind / Overstory strings and confirmed **failing on the current code** before the fix.

---

## Setup

- [X] T001 Read spec.md, plan.md, data-model.md and the current `core/cv_agent/` sources (`lint.py`, `lint_config.py`, `prompts.py`, `nodes.py`, `state.py`, `review.py`, `cli.py`) to confirm integration points before editing.

## US2 — notes checklist + deterministic verifier + `thread_ban_list` (foundational)

- [X] T002 [P] [US2] Write the regression test for the note splitter + verifier in `tests/test_cv_agent_gate.py`, seeded with the Hivemind/Overstory/Jobgether reject-note strings (defects 3/4/12/13); confirm it **fails** (module `core/cv_agent/notes.py` does not exist yet).
- [X] T003 [US2] Add `note_items` (list of `{text, status, source}`) and the per-thread `thread_ban_list` to `core/cv_agent/state.py`, accumulated across passes.
- [X] T004 [US2] Implement the splitter (one item per line; per sentence when a single paragraph) and the deterministic verifier (`remove`/`drop`/`no "X"` → absent; `replace "X" with "Y"` → X absent + Y present; else `unverified`) as pure functions in new `core/cv_agent/notes.py`; the T002 test now passes.
- [X] T005 [US2] Wire the splitter + verifier into the reject flow (`core/cv_agent/nodes.py` `approval_gate` + `tailor_cv`); append each verified removal to `thread_ban_list`.

## US3 — gaps are angles, never claims

- [X] T006 [P] [US3] Write the regression test: `prompts.py` contains no "concept/awareness" instruction and the tailor node emits `uncovered_gaps` into `review.json`; confirm it **fails**.
- [X] T007 [US3] Remove the "concept/awareness" instruction from `core/cv_agent/prompts.py`; add the new gap rule (cover a gap only with a master fact anchored on the role that had it; never hedge); emit `uncovered_gaps` via `core/cv_agent/review.py`.
- [ ] T008 [US3] *(Jean, by hand — prose path)* copy `cv_data_master.json` aside, then remove the `_note` "concept/awareness" line from `.cv_pipeline/cv_data_master.json`.

## US1 — revision mode (reject / lint retry / critique retry)

- [X] T009 [P] [US1] Write the regression test for `revision_diff`: a **reject** pass, a **lint-retry** pass and a **critique-retry** pass each carry the prior `cv_content` and emit a `revision_diff`; confirm it **fails**.
- [X] T010 [US1] In revision mode (any `tailor_cv` pass with a prior `cv_content`), make `tailor_cv` (`core/cv_agent/nodes.py`) carry previous `cv_content` + open `note_items` + master-as-anchor, instructing "change only what the notes or failed lint target"; compute `revision_diff` into `review.json`.

## US4b — critique notes are a checklist too

- [X] T011 [P] [US4b] Write the regression test: a `factuality_violations` entry quoting a CV string becomes a `remove` item (`source="critique"`), gated on verbatim-after-normalisation match; confirm it **fails** (extraction not wired yet).
- [X] T012 [US4b] Update the critique prompt (`core/cv_agent/prompts.py`) to quote exact CV strings with `"…"` / `« … »` inside `factuality_violations`; extract those spans only (never `notes`/`coverage`), gate on verbatim match (case, whitespace, `&`↔`and`, quote style), and emit `note_items` with `source="critique"` (non-matches → `unverified`).

## US4 + US4c — lint extensions

- [X] T013 [P] [US4] Write the regression test for `spaced_dash`, `unsupported_terms` (fact-fields + token stem), `notes_applied` and the extended `banned_phrases`, seeded with the Jobgether/Hivemind strings (spec FR-013, FR-017); confirm each **fails**.
- [X] T014 [P] [US4] Add `spaced_dash` to `core/cv_agent/lint.py` and mark it retryable in `core/cv_agent/lint_config.py`.
- [X] T015 [P] [US4c] Add the in-house stemmer + stop-list (must include "customer", "success", "partnership") to `core/cv_agent/lint_config.py`; implement `unsupported_terms` scanning `profile`/`title`/competencies token-level against master fact fields.
- [X] T016 [US4] Add `notes_applied` (fails when any `note_items` entry is `open`) and extend `_check_banned_phrases` to the union of `lint_config.BANNED_PHRASES` + `thread_ban_list` in `core/cv_agent/lint.py`; mark both retryable (depends on T003–T005).

## US6-4 / US6-5 — warnings only (Phase 1, not the budget split)

- [X] T017 [P] [US6-4/US6-5] Write the regression test: a CV reaching Gate 2 with `lint_ok: false` yields `failed_lint` in `review.json` + a Gate 2 warning; an unresolved critique yields `critique_unresolved: true` + the `warn=…` result-line flag; confirm it **fails**.
- [X] T018 [US6-4/US6-5] Implement the warnings: write `failed_lint` and `critique_unresolved` (+ open notes) into `review.json` (`core/cv_agent/review.py`); show the warning at Gate 2 and append the result-line flag `review <path> <thread_id> warn=critique_unresolved` (`core/cv_agent/cli.py`).

## Polish & validation

- [X] T019 [P] Add multi-line input to Gate 2 and the Gate 1 directives prompt in `core/cv_agent/cli.py` (read until an empty line; echo the captured note + item count).
- [X] T020 Ensure `review.json` stays ≤ 20 KB with the new fields (SC-004).
- [ ] T021 Run `ruff check .` + full `pytest tests/`, then the SC-008 (Jobgether) and SC-001 (Hivemind) replays per quickstart.md.

---

## Dependencies & Execution Order

- **US2 (T002–T005) is foundational**: US4b (T012) and `notes_applied`/`banned_phrases` (T016) depend on it.
- **US3 (T006–T008)** and **US1 (T009–T010)** are independent; run in parallel with US2.
- **US4/US4c (T013–T016)**: `spaced_dash` (T014) and `unsupported_terms` (T015) are independent; `notes_applied`/`banned_phrases` (T016) wait on US2.
- **US6-4/US6-5 warnings (T017–T018)** depend on the `review.json` + Gate 2 plumbing from US1/US2/US3.
- **Polish (T019–T021)** last.

## Definition of done

Phase 1 ships whole: **SC-008** (Jobgether) + **SC-001** (Hivemind) both pass, plus `ruff check .`
and the full `pytest` suite green. Replay both before any Phase 2 work.
