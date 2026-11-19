# Feature Specification: CV agent revision fidelity (patch revisions, gap discipline, JD-echo lint)

**Feature branch**: `036b-cv-agent-revision-fidelity`
**Status**: Draft (2026-10-28, extended 2026-10-31 with the former spec 046 "CV master hygiene", extended 2026-11-19 with the Jobgether run), ready for `/speckit.clarify`
**Scope**: `core/cv_agent/` (incl. the interactive gates in `cli.py`) plus `.cv_pipeline/cv_data_master.json` (facts, `_note`, versioning). Amends spec 036. **Not part of the API roadmap.**

## Origin

First real review of the spec-036 loop: Hivemind Capital, Director of Product, Tokenization
(job `2279da59ed44885eb480`, 2026-10-27). Two human rejects before approval. Defects observed,
checked against source on `044b-dev-quality-gates`:

1. **Gap-filler.** Gate 1 gaps became CV claims: "staking infrastructure & portfolio intelligence
   (concept/awareness)", "on-chain asset migration awareness", "sense of urgency".
   Root cause is our own instructions, not the model: `prompts.py:81` ("at most assume it as
   'concept/awareness' in competencies") and the master `_note` ("l'assumer en 'concept/awareness'").
2. **JD echo.** Bullets restated posting wording ("builder culture and entrepreneurial spirit",
   "demonstrating strong commercial judgement", "ensuring timely delivery of technical milestones").
3. **Revision regression.** `tailor_cv` regenerates the whole CV from the master on every pass,
   with notes appended. Pass 3 re-introduced "on-chain asset migration" (absent from master) in
   profile and competencies, dropped "DAO governance" requested in reject 1, and brought back a
   filler profile sentence.
4. **Notes partly applied.** After reject 1, "£ → €" and "no spaced dashes" were ignored;
   "teams of 5" was over-applied into "teams of 5 in every PM role", contradicting the bullets
   (5–10, a squad of 8, up to 12).
5. **Silent self-critique.** `critique` = `{needs_revision: false, notes: []}` on a draft holding
   an unsupported claim.
6. **Lint gaps.** `em_dash` only checks U+2014; `facts_numbers` passed `£3.5M` because the master
   itself holds `£3.5M`; nothing checks domain claims absent from the master.
7. **Shared budget (to verify).** `revision_count` reached `REVISION_LIMIT = 3` after two rejects,
   which appears to leave no automatic lint retry for the final pass.

### Second origin (merged from spec 046, 2026-10-31)

Runs chargecloud (`697f0545f86f478bab1d`, 2026-10-11) and Overstory, Staff PM Machine Learning
(job `1bc72ab2f2292a6018d0`, 2026-10-31). Checked against source at `b015cc8`.

8. **Master phrasing leaks into every CV.** The agent has no cross-application memory: it reads
   only the posting and `cv_data_master.json` (read-only, `renderer.load_master()`), never past
   `cv_outputs/`. But the master is half data, half finished CV: profile and competencies are
   ready-made sentences, and wording written for past applications was saved into it. Two lines
   recur in every CV and the user finds them incorrect or useless:
   `["Leadership", "Led cross-functional delivery teams of 5 in every PM role, without formal authority."]`
   (the over-applied note of defect 4, persisted in the master) and
   `"...hands-on builder – job-agent, an open-source autonomous job-search agent running in production (23 scrapers, 2026)"`.
9. **Time-volatile numbers in the master.** "23 scrapers" is correct today (`discover_scrapers()`
   returns 23 enabled classes: 13 boards, 8 ATS incl. Greenhouse, 2 company sites) but will go
   stale silently; as the master is the `facts_numbers` allowlist, lint can never flag it.
10. **Instructions stored as data.** `MASTER_ANCHOR` (`prompts.py:131`) dumps the whole master,
    including `_note` (a long FR/EN rule set) and the `optional_*` sections, into the tailor and
    critique prompts. Rules live in two places and drift (see US3, which edits both).
11. **No history.** `.cv_pipeline/` is outside the repo and not versioned: nobody can tell who
    changed a master line, when, or for which application.
12. **Interactive reject notes truncated to one line.** `cli.prompt_approval_gate` reads notes with
    a single `input()`. A pasted multi-line note kept only its first line
    ("Add what is missing for this role, without inventing anything:"); the next lines were
    swallowed by the Gate 2 menu loop as invalid choices (`(enter 1 / 2)`). No accidental approval,
    but a full revision round was spent with no actionable note.
13. **New unsupported claims, silent critique again (Overstory).** After a valid reject, the CV
    gained "geospatial-adjacent data contexts" (profile and competencies, no geospatial fact in
    the master) and "ML-powered product delivery" (no role supports it), while the requested
    Euler Hermes re-angle was not applied. `critique` returned `needs_revision: false`, no
    violations (defects 1 and 5 again).
14. **Gate reached with a failing lint.** After the revision limit, Gate 2 showed a CV with
    `lint_ok: false` (`em_dash`: "0 to 1 — from MVP") (defect 7 again).

### Third origin (2026-11-19)

Run Jobgether, Product Manager, Network & Accounts (job `14e26a4c64ffddf932a9`), `--auto`.
One human reject before approval.

15. **Critique right, revisions deaf.** Unlike defects 5/13, `self_critique` was correct
    (`needs_revision: true`) and named every invented claim: "subscription & checkout experiences",
    "entity resolution & duplicate-record handling" (competencies), "built data-quality and
    entity-matching solutions" (profile), "Customer Success partnership". Three tailor passes kept
    all of them. Critique notes are never verified, only human `--reject` notes would be (US2).
16. **Profile claims escape the keyword lint.** "entity-matching" (profile prose) does not match the
    ATS keyword "Entity Resolution", so US4 `unsupported_terms` as written would not catch it.
17. **Gate reached with an unresolved critique.** After `REVISION_LIMIT`, the review bundle carried
    `lint_ok: true` but `critique.needs_revision: true`; nothing flagged it to the reviewer.
18. **Gap-filler again (defect 1).** Every invented claim came straight from `fit_analysis.gaps`.
19. **"23 scrapers" leaked again (defect 8).**

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Revisions patch the previous draft (Priority: P1)

On a reject or a lint retry, `tailor_cv` works from the **previous `cv_content`**, not from a
fresh re-angle of the master. The master stays in the prompt as the fact anchor only.

**Acceptance**
1. In revision mode the prompt carries: previous `cv_content`, the open note items (US2), the
   master as fact anchor. Instruction: change only what the notes or failed lint checks target.
2. `review.json` gains `revision_diff`: `[{path, before, after}]` for every text field that
   changed since the previous pass (e.g. `roles[3].bullets[0]`), so the reviewer reads the delta,
   not the whole CV again.
3. A first pass (no prior draft) behaves as today.

### User Story 2 — Notes become a checklist (Priority: P1)

**Acceptance**
1. `--reject` notes are split into atomic items (one per line, or per sentence when given as a
   paragraph) and stored as `note_items: [{text, status}]`, accumulated across passes.
2. Deterministic verification after each pass, no LLM:
   - `remove "X"` / `drop "X"` / `no "X"` → `X` absent from all CV text → `applied`, else `open`.
   - `replace "X" with "Y"` / `"X" → "Y"` → `X` absent and `Y` present.
   - Anything else → `unverified` (shown to the reviewer, not retried).
3. Every string removed by a note joins a **per-thread ban list** checked by `banned_phrases` on
   all later passes, so a fix cannot regress (defect 3).
4. `review.json` gains `notes_checklist`; an `open` item fails a new retryable lint check
   `notes_applied`.
5. The interactive Gate 2 (and the Gate 1 directives prompt) accept multi-line input: read until
   an empty line (or EOF), and echo back the captured note with its item count before revising
   (defect 12). `--reject` and `--directives` on the command line are unchanged.

### User Story 3 — Gaps are angles, never claims (Priority: P1)

**Acceptance**
1. Remove the "concept/awareness" instruction from `prompts.py` and from the master `_note`.
   New rule in both: a gap is covered only by a fact already in the master (including
   `optional_bullets` / `optional_roles`), anchored on the role that had it; otherwise it stays
   uncovered. Never hedge ("awareness", "concept", "familiarity", "exposure to").
2. `review.json` gains `uncovered_gaps`: gaps the CV deliberately does not address (material for
   the cover letter or interview prep, not the CV).
3. `BANNED_PHRASES` (generic, tracked) extended with the hedges and stock filler seen in this run:
   "awareness", "(concept", "sense of urgency", "builder culture", "entrepreneurial spirit",
   "demonstrating strong", "fast-paced", "startup-like". Final list settled at clarify.

### User Story 4 — Lint extensions (Priority: P1)

| id | Rule | Retryable |
|----|------|-----------|
| `spaced_dash` | No ` – ` or ` - ` between words in profile, competencies, bullets. Allowed in `dates`, role `title`, `sub`, education | yes |
| `unsupported_terms` | Each ATS keyword (`requirements.ats_keywords`) and each competency item present in the CV must appear in the master (case-insensitive, light normalisation). Catches "on-chain asset migration", "staking", "tokenization" | yes |
| `jd_echo` | No 5-word shingle shared between a CV text field and the job description, unless the shingle is also in the master | informational first (see clarify) |
| `notes_applied` | See US2-4 | yes |

Each check gets a unit test seeded with the exact defect strings from this run.
Personal data (master-derived allowlists) stays out of the repo, as in spec 036.

### User Story 4b — Critique notes are a checklist too (Priority: P1)

**Acceptance**
1. Each `self_critique` note that quotes a CV string (quoted text or a `'...'` span) produces a
   `remove "X"` item in `note_items` (source `critique`), verified by the US2 deterministic verifier
   and added to the per-thread ban list once applied (defect 15).
2. An `open` critique item fails `notes_applied` like a human note.
3. `notes_checklist` in `review.json` shows the source of each item (`reject` / `critique`).

### User Story 4c — Unsupported claims in prose (Priority: P1)

**Acceptance**
1. `unsupported_terms` also scans `profile` and `title`: every noun phrase built on a term from
   `requirements.ats_keywords` or `fit_analysis.gaps` (stem match: "entity-matching" ~ "Entity
   Resolution" via the shared head term "entity") must appear in the master (defect 16).
2. Stem matching rules and stop-words settled at clarify; seed with "entity-matching",
   "subscription & checkout", "Customer Success partnership".

### User Story 5 — Self-critique must show its evidence (Priority: P2)

**Acceptance**
1. `self_critique` receives the notes checklist and `uncovered_gaps`, and must return, for every
   claim in `profile` and `competencies`, the role bullet or master field that supports it.
2. A claim with no support, or a generalisation contradicted by a bullet (e.g. "teams of 5 in
   every PM role" vs "squad of 8"), sets `needs_revision=true`.
3. An empty `coverage` list is invalid output and counts as `needs_revision=true` (bounded by the
   existing limit, so no infinite loop).

### User Story 6 — Separate budgets for automatic and human revisions (Priority: P2)

**Acceptance**
1. Human rejects no longer consume `REVISION_LIMIT`; they are counted by `reject_count`.
2. Each human reject resets the automatic budget for that pass (lint + critique retries).
3. Verify first whether defect 7 is real; if not, document and close this story.
4. Defect 14 confirms it is real for `em_dash`. Whatever the budget design, a CV with
   `lint_ok: false` reaching Gate 2 is shown with a prominent warning listing the failed checks.
5. Same for an unresolved critique (defect 17): if the last `critique.needs_revision` is true,
   `review.json` gains `critique_unresolved: true` with the open notes, the `--auto` result line
   reads `CV_AGENT_RESULT review-warn ...`, and interactive Gate 2 shows the warning.

### User Story 7 — The master holds facts, not phrasing (Priority: P1)

Principle: phrasing is produced per posting by the agent. A per-application correction goes
through that run's directives or reject notes, never into the master. The master changes only to
fix a wrong or missing fact, deliberately, by the user.

**Acceptance**
1. `MASTER_ANCHOR` injects the master **without `_note`**. The durable `_note` rules (factual
   integrity, current role first then reverse-chronological, title adaptation, AI/Web3
   modulation, optional sections policy, in-progress courses) move into `TAILOR_CV_PROMPT` /
   critique prompts where not already present. plan.md lists each `_note` rule as kept /
   already covered / dropped. This supersedes the `_note` part of US3-1: the new gap rule goes in
   the prompts only.
2. New retryable lint `master_verbatim`: fails when a generated `profile` sentence or competency
   value reproduces a master `profile` sentence or competency value verbatim, or shares a run of
   >= N consecutive words with it (N at clarify, proposal 8, case/punctuation-insensitive). Role
   bullets are excluded. Seed: the Leadership line and the job-agent line above.
3. Validator `python -m core.cv_agent.master_check` (read-only) reports: competency values written
   as sentences (trailing period, finite verb such as "Led" / "Owned", length threshold);
   time-volatile counts outside roles (number + countable noun: scrapers, sources, users...);
   instruction-like keys (`_note`). Non-zero exit on findings, runnable in the dev quality gate
   (spec 044b) against a fixture master.

### User Story 8 — Master versioning and traceability (Priority: P2)

**Acceptance**
1. `.cv_pipeline/` gets local version control (private git repo, never pushed to a public
   remote; personal data never committed to `job_agent`). `master_check` warns on uncommitted
   changes to `cv_data_master.json`.
2. Guard test: no `core/cv_agent` module opens `MASTER_CV_PATH` for writing.
3. `review.json` also carries `user_directives` (Gate 1), next to `refine_notes`, so a reviewer
   sees why a CV deviates from the master.

## Requirements

- **FR-001** Revision-mode `tailor_cv` per US1; first pass unchanged.
- **FR-002** `note_items`, deterministic verifier, per-thread ban list per US2 (pure Python, unit-tested).
- **FR-003** "concept/awareness" removed from `prompts.py` and the master `_note`; new gap rule per US3.
- **FR-004** `spaced_dash`, `unsupported_terms`, `jd_echo`, `notes_applied` in `lint.py`; config in `lint_config.py`.
- **FR-005** `review.json` gains `revision_diff`, `notes_checklist`, `uncovered_gaps`, `user_directives`; still ≤ 20 KB.
- **FR-006** Self-critique evidence contract per US5.
- **FR-007** Budget split per US6 (after verification).
- **FR-008** Master data fixes (outside the repo, done with the user in chat, not by Claude Code,
  after the master is committed per US8): Accenture budget currency; DAO governance fact if
  confirmed; remove the Leadership competency line; job-agent described by stable facts (what it
  does, stack, in production, "open source" only if the repo is public), no scraper count;
  competencies as keyword lists; `_note` removed once US7-1 has landed.
- **FR-009** `file_and_record`, `publish`, scorer, DB schema unchanged. Interactive mode unchanged
  except multi-line input (US2-5) and the failed-lint warning at Gate 2 (US6-4).
- **FR-010** `_note` out of `MASTER_ANCHOR`, rules mapped into prompts (US7-1).
- **FR-011** `master_verbatim` lint (US7-2) and `master_check` validator (US7-3).
- **FR-012** Master versioning, write guard test, `user_directives` in `review.json` (US8).
- **FR-013** Seed `unsupported_terms` (US4) and the US5 evidence tests with the Overstory strings:
  "geospatial-adjacent", "ML-powered product delivery".
- **FR-014** Critique notes feed `note_items` with source `critique` (US4b).
- **FR-015** `unsupported_terms` extended to `profile` and `title` with stem matching (US4c).
- **FR-016** `critique_unresolved` flag, `review-warn` result status, Gate 2 warning (US6-5).
- **FR-017** Seed tests with the Jobgether strings (defects 15–16).

## Non-goals

- An LLM-as-judge inside the agent; the reviewer (Claude in chat or the human) stays outside.
- Changing Gate 1: gaps are still produced, they are useful as angles.
- Anything API / `web/` / chat / tracker UI; scorer changes.

## Success criteria

- **SC-001** Replay Hivemind (`2279da59ed44885eb480`) with the two original reject notes: the
  first revision has every checkable note `applied`, and `unsupported_terms` finds nothing.
- **SC-002** Each new lint check fails on its seeded defect from this run and passes on the
  approved Hivemind CV once "on-chain asset migration" is removed.
- **SC-003** Fresh runs on 3 postings (FELFEL, Pennylane, CRS): record ship / small patch / rewrite
  and number of rejects, compared with the spec-036 baseline.
- **SC-004** `review.json` ≤ 20 KB with the new fields.
- **SC-005** `tests/test_cv_agent_gate.py` and the spec-036 lint tests stay green.
- **SC-006** `master_check` flags the current master (Leadership sentence, "23 scrapers", `_note`)
  and passes on a cleaned fixture; `master_verbatim` fails on the seeded Leadership line and passes
  once reworded.
- **SC-007** Replay Overstory (`1bc72ab2f2292a6018d0`) with the multi-line reject note: every line
  is captured, "geospatial-adjacent" is caught by `unsupported_terms` or the critique, and Gate 2
  is never reached silently with `lint_ok: false`.
- **SC-008** Replay Jobgether (`14e26a4c64ffddf932a9`) in `--auto` with no reject: the bundle
  reaching the reviewer contains none of "subscription", "checkout", "entity resolution",
  "entity-matching", "Customer Success"; or, if the budget runs out, it carries
  `critique_unresolved: true` and the `review-warn` status.

## Open questions (for `/speckit.clarify`)

1. Master: was the Accenture budget really in £, or is `£3.5M` a master error (should be €)?
2. Master: add "DAO governance" as a fact (where, with what wording)? Reject 1 requested it but
   the master has no such entry, which is likely why pass 3 dropped it.
3. `jd_echo`: retryable or informational? Shingle size 5 or 6?
4. `unsupported_terms`: compare against the whole master text, or only fact fields (excluding `_note`)?
5. Note splitting: require one note per line in `--reject`, or also split paragraphs on sentences?
6. `master_verbatim`: threshold N, and does it also cover the CV `title`?
7. Master versioning: private git repo inside `.cv_pipeline/` only, or also a private remote on
   verva / Nextcloud for backup?
8. `master_check`: hard-fail the agent run on findings, or warn only?
9. Is the job-agent repo public (needed to state "open source" as a fact)?
10. Merge order with US3: implement US7-1 (`_note` out of the prompt) first, so the gap rule is
    written once, in the prompts.
11. US4b: extract critique items only from quoted strings, or also ask the critique to return a
    structured `remove: [...]` list (more reliable, small prompt change)?
12. US4c: stem matching vs a small curated synonym map per keyword; risk of false positives on
    common heads ("data", "platform") needs a stop-list.
13. `review-warn`: new status string, or keep `review` and rely on the JSON flag (callers parse the
    first token)?
