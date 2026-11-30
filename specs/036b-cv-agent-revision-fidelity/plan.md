# Implementation Plan: CV agent revision fidelity — Phase 1

**Branch**: `036b-cv-agent-revision-fidelity` | **Date**: 2026-11-20 | **Spec**: `specs/036b-cv-agent-revision-fidelity/spec.md`

**Input**: Feature specification from `/specs/036b-cv-agent-revision-fidelity/spec.md`

## Summary

Phase 1 of the spec-036 revision-fidelity patch. Five user stories plus the
US6-4/US6-5 warnings, one build scope:

- **US3** — gaps are angles, never claims (gap rule in the prompts only; the master `_note` line is removed by hand).
- **US1** — revisions patch the *previous* draft instead of re-angling the master; emit `revision_diff` (revision mode = reject / lint retry / critique retry).
- **US2** — human reject notes become a deterministic checklist (`note_items`) with a pure-Python verifier and the per-thread `thread_ban_list`.
- **US4b** — critique findings become the same checklist (deterministic extraction from `factuality_violations`).
- **US4 + US4c** — deterministic lint extensions: `spaced_dash`, `unsupported_terms` (fact-fields allowlist + token-level stem matching), `notes_applied`, and the extended `banned_phrases`.
- **US6-4/US6-5 warnings** — `failed_lint` + `critique_unresolved` in `review.json`, Gate 2 warning, and the `warn=…` result-line flag (not the budget split).

Deferred: `jd_echo` (Phase 2), US5 / US6 budget split (Phase 2), US7/US8/FR-008 (Phase 3).

Definition of done is two replays: **SC-008** (Jobgether) and **SC-001** (Hivemind).

## Technical Context

- **Language/Version**: Python 3.11
- **Primary Dependencies**: LangGraph (`core/cv_agent` graph + `interrupt()` HITL), `pypdf` (lint page count). **No new dependencies** — the stemmer is in-house.
- **Storage**: files only — `review.json` per run, `.cv_pipeline/cv_data_master.json` (read-only). No DB.
- **Testing**: `pytest` — extend `tests/test_cv_agent_gate.py` + the spec-036 lint tests.
- **Target Platform**: macOS CLI (dev) / Docker `agent` container (prod, via API).
- **Project Type**: Python package / CLI agent.
- **Performance Goals**: n/a (single-threaded, one run at a time).
- **Constraints**: `review.json` ≤ 20 KB (SC-004); every new check deterministic (zero LLM); personal data stays out of the repo.
- **Scale/Scope**: solo; one agent run at a time.

## Constitution Check

- **IV (deterministic structure)** — PASS. The note verifier, per-thread ban list, `spaced_dash`, `unsupported_terms` stem matching and `notes_applied` are pure Python. The pre-existing `critique.needs_revision` / `factuality_violations` are LLM-structured (spec 036); Phase 1 adds no new LLM-structured control flow — US4b extracts `remove` items **deterministically** from quoted spans (clarify Q11, Option A). The "gate the revise on ≥1 verified span" note is captured in the spec.
- **V (surgical)** — PASS. Edits confined to `core/cv_agent/` + `tests/`.
- **II (prose vs code)** — PASS. The master `_note` "concept/awareness" line is a **by-hand prose** edit (Jean); the gap rule is **code** (`prompts.py`).
- I, III, VI–XI — not applicable (no scraping/API/schema/multi-user change).

## Project Structure

### Documentation (this feature)

```text
specs/036b-cv-agent-revision-fidelity/
├── plan.md          # this file
├── research.md      # clarify outcomes (no open research for Phase 1)
├── data-model.md    # note_items, ban list, review.json additions, lint ids
├── quickstart.md    # replay validation (SC-008 / SC-001)
└── tasks.md         # Phase 1 task list
```

### Source Code

```text
core/cv_agent/
├── lint.py            # + spaced_dash, unsupported_terms, notes_applied, banned_phrases
├── lint_config.py     # + stem stop-list ("customer"/"success"/"partnership" + generic heads)
├── notes.py           # NEW: note splitter + deterministic verifier (pure Python)
├── prompts.py         # US3 gap rule (drop "concept/awareness"); US4b quoting instruction
├── nodes.py           # US1 revision mode; US2 note_items wiring; US4b critique extraction
├── state.py           # + note_items, per-thread ban list
├── review.py          # + revision_diff, notes_checklist, uncovered_gaps
└── cli.py             # US2 multi-line input (Gate 1 directives + Gate 2)

tests/
└── test_cv_agent_gate.py   # + regression tests seeded with Jobgether/Hivemind/Overstory strings
```

**Structure Decision**: single package `core/cv_agent/`; one new small module `notes.py`
holds the splitter + verifier (the only new unit of code; everything else extends
existing files).

## Complexity Tracking

None — no constitution violations to justify.
