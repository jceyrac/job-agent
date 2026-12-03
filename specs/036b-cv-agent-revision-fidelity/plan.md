# Implementation Plan: CV agent — Phase 1b (US9 "Select, don't write")

**Branch**: `036b-cv-agent-revision-fidelity` | **Date**: 2026-12-03 | **Spec**: `specs/036b-cv-agent-revision-fidelity/spec.md` (§US9)

## Summary

Phase 1 shipped the *detection* side (notes checklist, lint extensions, warnings). Defect 20
showed that detection is not enough: even with the master and prompts fixed, the LLM still
turned `fit_analysis.gaps` into competency/bullet claims and the self-critique stayed silent.

Phase 1b removes the failure structurally. The LLM **never writes a factual section**. A new
deterministic step `select.py` assembles roles, bullets, competencies, education, languages and
interests **verbatim** from the master, each item scored by stem overlap (the US4c stemmer) with
`requirements.ats_keywords` + `critical_requirements`, capped per role (5 current / 4 / 4 / 2
older) and to 4–6 competency groups. The LLM writes only `title` and `profile`, from the selected
items as its only material. A hard-fail lint `verbatim_from_master` guarantees every factual line
is an exact master string — an invented claim is now impossible, not just detectable.

Definition of done: **SC-009** (Jobgether replay) → SC-001 (Hivemind) → one fresh posting.

## Technical Context

- **Language/Version**: Python 3.11
- **Primary Dependencies**: LangGraph, `pypdf`. **No new dependencies** — reuse the US4c stemmer (`_stem` / `_tokenize` in `lint.py`).
- **Storage**: files only — `review.json`, `.cv_pipeline/cv_data_master.json` (read-only). No DB.
- **Testing**: `pytest` — new `tests/test_cv_agent_select.py` + extend `tests/test_cv_agent_revision_fidelity.py`.
- **Target Platform**: macOS CLI / Docker `agent` container.
- **Performance Goals**: n/a — single-threaded per run.
- **Constraints**: `review.json` ≤ 20 KB; selection deterministic (Constitution IV); no new LLM-structured control flow.
- **Scale/Scope**: solo; one run at a time.

## Constitution Check

- **IV (deterministic structure)** — PASS, and this *is* the fix. Factual sections are assembled by
  code (stem-overlap scoring, ties keep master order), never by the LLM; the LLM writes only
  `title` + `profile` (prose). `verbatim_from_master` is a hard-fail deterministic invariant, not a
  revision target (a failure is a code bug, not a revision loop).
- **V (surgical)** — PASS: confined to `core/cv_agent/` + `tests/`.
- **II (prose vs code)** — PASS: no prose/config change; master bullets remain facts (their
  well-writtenness is the FR-008 responsibility, not this step).
- I, III, VI–XI — not applicable (no scraping/API/schema/multi-user change).

## Project Structure

```text
core/cv_agent/
├── select.py          # NEW: select_cv() — deterministic scoring, selection, assembly
├── nodes.py           # tailor_cv → select + LLM(title/profile) only; revision mode limited to title/profile
├── lint.py            # + verbatim_from_master (hard fail; NOT retryable)
├── review.py          # + selection block (included bullets + scores, excluded)
└── lint_config.py     # no change (verbatim_from_master is intentionally not in RETRYABLE_LINT_IDS)

tests/
├── test_cv_agent_select.py               # NEW: scoring / caps / assembly / determinism
└── test_cv_agent_revision_fidelity.py    # + US9 seeded tests (verbatim_from_master, notes→selection)
```

**Structure Decision**: one new module `select.py`. The stemmer stays in `lint.py` and is imported
by `select.py`; if an import cycle appears, promote `_stem`/`_tokenize` to a small `stem.py` (no
behaviour change).

## Key design points

- **Scoring** = overlap of item stems with keyword/`critical_requirements` stems; ties keep master
  order (Q14). Caps per Q15 (5 / 4 / 4 / 2 bullets, 4–6 competency groups).
- **`tailor_cv`** builds `cv_content` = `select_cv(...)` merged with LLM `title` + `profile`; the
  cover letter / recruiter message / self-critique keep reading the assembled CV.
- **`verbatim_from_master`** runs in `run_lint` and returns `fail` on any non-exact factual line —
  informational-only in the sense that it never routes to `tailor_cv` (a fail means a code bug).
- **Notes** `remove "X"` / `add "X"` act on the *selection* (deselect / select a master item), not
  on wording; title/profile notes use the existing US1 revision path.

## Complexity Tracking

None.
