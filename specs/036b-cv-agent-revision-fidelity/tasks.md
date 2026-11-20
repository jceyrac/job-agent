# Tasks: CV agent revision fidelity — Phase 1

**Input**: `specs/036b-cv-agent-revision-fidelity/` (spec.md, plan.md, data-model.md, quickstart.md)
**Scope**: **Phase 1 of the spec's Delivery Phases only** — US3, US1, US2, US4b, US4 + US4c.
`jd_echo` / US5 / US6 are Phase 2; US7 / US8 / FR-008 are Phase 3.

**Format**: `[ID] [P?] [Story] Description`

---

## Setup

- [ ] T001 Read spec.md, plan.md, data-model.md and the current `core/cv_agent/` sources (`lint.py`, `lint_config.py`, `prompts.py`, `nodes.py`, `state.py`, `review.py`, `cli.py`) to confirm the integration points before editing.

## Foundational — US2 note_items + verifier + ban list

**Goal**: the deterministic note checklist that US4b and `notes_applied` build on.

- [ ] T002 [US2] Add `note_items` (list of `{text, status, source}`) and a per-thread `banned_phrases` list to `core/cv_agent/state.py`, accumulated across passes (the checklist form of today's `refine_notes`).
- [ ] T003 [US2] Implement the note splitter (one item per line; per sentence when a single paragraph) and the deterministic verifier (`remove`/`drop`/`no "X"` → `X` absent; `replace "X" with "Y"` → `X` absent + `Y` present; else `unverified`) as pure functions in a new `core/cv_agent/notes.py`.
- [ ] T004 [US2] Wire the splitter + verifier into the reject flow (`core/cv_agent/nodes.py` `approval_gate` + `tailor_cv`), and append each verified removal to the per-thread `banned_phrases`.
- [ ] T005 [US2] Unit-test the splitter + verifier seeded with the Hivemind / Overstory / Jobgether reject-note strings in `tests/test_cv_agent_gate.py`.

**Checkpoint**: reject notes become a tracked checklist with deterministic apply/verify.

## US3 — gaps are angles, never claims

- [ ] T006 [US3] Remove the "concept/awareness" instruction from `core/cv_agent/prompts.py` and add the new gap rule (cover a gap only with a master fact anchored on the role that had it; never hedge).
- [ ] T007 [US3] Emit `uncovered_gaps` from the tailor node into `review.json` via `core/cv_agent/review.py`.
- [ ] T008 [US3] *(Jean, by hand — prose path)* remove the `_note` "concept/awareness" line from `.cv_pipeline/cv_data_master.json`.

## US1 — revisions patch the previous draft

- [ ] T009 [US1] In revision mode, make `tailor_cv` (`core/cv_agent/nodes.py`) carry the previous `cv_content` + open `note_items` + master-as-anchor, instructing "change only what the notes or failed lint target".
- [ ] T010 [US1] Compute `revision_diff` (`[{path, before, after}]` per changed text field) and write it into `review.json` via `core/cv_agent/review.py`.

## US4b — critique notes are a checklist too

- [ ] T011 [US4b] Update the critique prompt (`core/cv_agent/prompts.py`) to quote exact CV strings with `"…"` or `« … »` inside `factuality_violations` entries.
- [ ] T012 [US4b] Extract quoted spans from `factuality_violations` entries only (never `notes`/`coverage`), gate each on verbatim-after-normalisation match (case, whitespace, `&`↔`and`, quote style), and turn matches into `note_items` with `source="critique"`; non-matches become `unverified`.

## US4 + US4c — lint extensions

- [ ] T013 [P] [US4] Add `spaced_dash` to `core/cv_agent/lint.py` (no ` – ` / ` - ` in profile, competencies, bullets; allowed in dates, role title/sub, education) and mark it retryable in `core/cv_agent/lint_config.py`.
- [ ] T014 [P] [US4c] Add a light in-house stemmer + stop-list (must include "customer", "success", "partnership") to `core/cv_agent/lint_config.py`, and implement `unsupported_terms` scanning `profile`/`title`/competencies token-level against master fact fields.
- [ ] T015 [US4] Add `notes_applied` (fails when any `note_items` entry is `open`) and the per-thread `banned_phrases` check to `core/cv_agent/lint.py`; mark both retryable (depends on T002–T004).
- [ ] T016 [US4] Seed unit tests for `spaced_dash`, `unsupported_terms`, `notes_applied` with the Jobgether / Hivemind defect strings (spec FR-013, FR-017).

## Polish & validation

- [ ] T017 Ensure `review.json` stays ≤ 20 KB with `revision_diff` / `notes_checklist` / `uncovered_gaps` (SC-004).
- [ ] T018 [P] Add multi-line input to Gate 2 and the Gate 1 directives prompt in `core/cv_agent/cli.py` (read until an empty line; echo the captured note + item count).
- [ ] T019 Run `ruff check .` + full `pytest tests/`, then the SC-008 (Jobgether) and SC-001 (Hivemind) replays per quickstart.md.

---

## Dependencies & Execution Order

- **US2 (T002–T005) is foundational**: US4b (T012) and `notes_applied`/`banned_phrases` (T015) depend on it.
- **US3 (T006–T008)** and **US1 (T009–T010)** are independent and can run in parallel with US2.
- **US4/US4c (T013–T016)**: `spaced_dash` (T013) and `unsupported_terms` (T014) are independent (`[P]`); `notes_applied` (T015) waits on US2.
- **Polish (T017–T019)** last.

## Definition of done

Phase 1 ships whole: **SC-008** (Jobgether) and **SC-001** (Hivemind) both pass,
plus `ruff check .` and the full `pytest` suite green. Replay both before any
Phase 2 work.
