# Feature Specification: CV agent revision fidelity (patch revisions, gap discipline, JD-echo lint)

**Feature branch**: `036b-cv-agent-revision-fidelity`
**Status**: Clarified + phased (2026-11-20); plan + tasks done; evals gate changes applied (2026-11-30). Build scope is **Phase 1 only** — see "Delivery Phases". Ready for `/speckit.implement` (Phase 1).
**Scope**: `core/cv_agent/` (incl. the interactive gates in `cli.py`) plus `.cv_pipeline/cv_data_master.json` (facts, `_note`, versioning). Amends spec 036. **Not part of the API roadmap.**

## Clarifications

### Session 2026-11-19

- **Q11** (US4b — how critique notes become `remove` items) → **A (deterministic extraction)**, with:
  - extract quoted spans **only from `factuality_violations` entries**, never from `notes`/`coverage`;
  - a span becomes a `remove` item **only if it matches the CV verbatim after normalisation** (case, whitespace, `&`↔`and`, quote styles); otherwise it is `unverified` and shown to the reviewer;
  - delimiters are **double quotes `"` and `« »` only** (not `'…'`), and the critique prompt must instruct quoting that way;
  - rejected the hybrid (C). Note: `factuality_violations` already drives `needs_revision` today, so a Constitution IV tension already exists. **Deferred**: gating the revise on **≥1 verified span** (if done later, scope it to the `factuality_violations` trigger only, never `notes`).
- **Q4** (US4 — `unsupported_terms` scope) → **A (fact fields only)**: compare against profile, competencies, roles, optional sections, education; exclude `_note` and versioning/metadata.
- **Q12** (US4c — prose matching) → **A (stem matching + stop-list), token-level**: no noun-phrase parser. Flag = a content word from `ats_keywords`/`gaps` whose stem appears in CV `profile`/`title` and in **no master fact field**. Light in-house stemmer (no new dependency); stop-list in `lint_config.py`, which must cover "customer", "success", "partnership". No synonym map.
- **Q5** (US2 — note splitting) → split on **lines**, and on **sentences when the note is a single paragraph** (already reflected in US2-1).
- **Q9** (FR-008 — "open source" fact) → the job-agent repo **is public**, so "open source" is a valid master fact.
- **Q1** (FR-008 — Accenture budget) → the Accenture budget is **€3.5M** (a master error; Jean fixes it by hand together with T008; the Geniac £ amounts are correct).
- **Q2** (FR-008 — DAO governance) → **no DAO governance fact** — Jean is not really active in it. For the SC-001 Hivemind replay, remove the DAO-governance line from the reject notes and treat any DAO-governance claim in the output as a failure.
- **Q13** (US6-5 — `review-warn`) → **resolved (built in Phase 1)**: keep `review` as the first token and append the flag(s) **last** — `warn=failed_lint` and/or `warn=critique_unresolved`.
- **Deferred**: Q3 (`jd_echo` retryable/informational, shingle size), Q6 (`master_verbatim` N + title), Q7 (master remote), Q8 (`master_check` hard-fail vs warn), Q10 (merge order — moot for Phase 1: US3 is prompts-only, US7 is Phase 3), and the Q11 "gate the revise on ≥1 verified span" note.

### Session 2026-12-03

- **Q14** (US9-2 — selection scoring) → **deterministic stem-overlap scoring** (the US4c stemmer over `requirements.ats_keywords` + `critical_requirements`); **no LLM** decides what is included. Ties keep master order.
- **Q15** (US9-1 — selection caps) → bullets **5 (current role) / 4 / 4 / 2 (older roles)**; **4–6 competency groups**.
- **Q16** (US9 — verbatim vs re-angle) → **verbatim for now**; revisit an opt-in light re-angle later (depends on the master bullets being well written, FR-008).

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

20. **Phase 1 replay still invents (2026-11-30).** SC-008 replay on `c99b45b` with the master
    already fixed (no "concept/awareness", `CV_PIPELINE_DIR` = `~/AI-Suite/.cv_pipeline`, read at
    run time) and the new gap rule in the prompt: the tailor still wrote "subscription & checkout
    lifecycle" and "Data Quality & Entity Resolution" into competencies from `fit_analysis.gaps`;
    `self_critique` returned no violations and empty `coverage`. Only the deterministic
    `unsupported_terms` (informational) caught it (`warn=failed_lint`). Conclusion: prompt rules +
    LLM self-critique cannot guarantee factual integrity while the LLM writes the factual sections.
    This motivates US9.

## Delivery Phases

- **Phase 1 (build scope of this spec)** — US3 (gap rule in the prompts only; the master `_note`
  "concept/awareness" line is removed by hand, not by code), US1, US2, US4b, US4 + US4c
  (`spaced_dash`, `unsupported_terms`, `notes_applied`, `banned_phrases` — **not** `jd_echo`),
  and **US6-4 + US6-5 warnings only** (failed-lint list + `critique_unresolved` in `review.json`,
  Gate 2 warning, result-line flag — **not** the budget split). Success: **SC-008** (Jobgether)
  and **SC-001** (Hivemind).
- **Phase 1b — select, don't write (US9)** — next build scope, decided 2026-11-30 after defect 20.
  Keeps Phase 1 as built (notes checklist, warnings, multi-line input, revision mode now limited
  to title/profile). Success: **SC-009**, then SC-008 / SC-001.
- **Phase 2** — US6 (the budget split, US6-1/2/3) only if still needed after US9. **US5 and
  `jd_echo` are superseded by US9** (bullets and competencies are no longer written by the LLM;
  the critique only reviews title/profile).
- **Phase 3** — US7, US8, FR-008 (master hygiene; consider moving to a separate spec 036c).

## User Scenarios & Testing *(mandatory)*

### User Story 9 — Select, don't write (Phase 1b, Priority: P1)

Principle: the LLM never writes a factual section. Roles, bullets, competencies and education
are **selected verbatim** from the master and assembled by code; the LLM writes only the CV
`title` and the `profile`. An invented competency or bullet becomes structurally impossible
(defects 1, 3, 13, 15, 18, 20), instead of being detected after the fact.

**Acceptance**
1. **Assembly in code.** A new deterministic step builds `cv_content` from the master plus a
   selection: roles in master order (current role first; titles, dates, subs, employers
   unchanged); per role, a subset of that role's master bullets plus its `optional_bullets`,
   **verbatim**, ordered by relevance, capped per role (Q15: 5 current / 4 / 4 / 2 older);
   `optional_roles` / `optional_education` included only when selected; 4–6 competency groups
   selected and ordered **verbatim**; languages and interests verbatim.
2. **Selection is deterministic** (Constitution IV): each master item is scored by stem overlap
   (the US4c stemmer) with `requirements.ats_keywords` + `critical_requirements`; ties keep master
   order. No LLM output decides what is included (Q14: deterministic stem-overlap, no LLM).
3. **The LLM writes title + profile only**, from the *selected* items as its only material; same
   title rules as today. `unsupported_terms` (title/profile scope) and the critique apply to these
   two fields only.
4. **Invariant check (new lint `verbatim_from_master`, retryable = no, hard fail):** every
   competency group, bullet, role title/date/sub and education line in the CV is an exact string
   from the master. A failure is a code bug, never a revision.
5. **Gaps** not matched by any selected item go to `uncovered_gaps` (US3-2), by construction.
6. **Notes map to selection where possible:** `remove "X"` where X is inside a selected item →
   deselect that item (no rewording); `add "X"` → select a master/optional item containing X,
   else `unverified`; any note on title/profile → regenerate those two fields only (US1 revision
   mode, now limited to them). Directives at Gate 1 (`--directives`) can force-include or exclude
   items by text.
7. `review.json` gains `selection`: per role, the included bullets with their scores, and the
   excluded ones, so the reviewer sees what was left out and can ask for it.

**Trade-off (accepted):** bullets are no longer re-angled per posting; wording quality now
depends on the master. Master bullets must therefore be well written, and `optional_bullets`
carry alternative angles (FR-008 work). US7-2 `master_verbatim` (which fails on verbatim master
text) is **superseded** for competencies; it only applies to `profile`.

### User Story 1 — Revisions patch the previous draft (Phase 1)

**Revision mode** = any `tailor_cv` pass that already has a prior `cv_content` — a human reject,
a lint retry, **or** a critique retry. In revision mode `tailor_cv` works from the **previous
`cv_content`**, not from a fresh re-angle of the master. The master stays in the prompt as the
fact anchor only. (All three entry points are tested — see tasks.)

**Acceptance**
1. In revision mode the prompt carries: previous `cv_content`, the open note items (US2), the
   master as fact anchor. Instruction: change only what the notes or failed lint checks target.
2. `review.json` gains `revision_diff`: `[{path, before, after}]` for every text field that
   changed since the previous pass (e.g. `roles[3].bullets[0]`), so the reviewer reads the delta,
   not the whole CV again.
3. A first pass (no prior draft) behaves as today.

### User Story 2 — Notes become a checklist (Phase 1)

**Acceptance**
1. `--reject` notes are split into atomic items (one per line, or per sentence when given as a
   paragraph) and stored as `note_items: [{text, status}]`, accumulated across passes.
2. Deterministic verification after each pass, no LLM:
   - `remove "X"` / `drop "X"` / `no "X"` → `X` absent from all CV text → `applied`, else `open`.
   - `replace "X" with "Y"` / `"X" → "Y"` → `X` absent and `Y` present.
   - Anything else → `unverified` (shown to the reviewer, not retried).
3. Every string removed by a note joins the per-thread **`thread_ban_list`** (state field), checked
   by the existing `banned_phrases` lint on all later passes. The check is extended to the union of
   the static `lint_config.BANNED_PHRASES` and `thread_ban_list`, and becomes retryable (defect 3).
4. `review.json` gains `notes_checklist`; an `open` item fails a new retryable lint check
   `notes_applied`.
5. The interactive Gate 2 (and the Gate 1 directives prompt) accept multi-line input: read until
   an empty line (or EOF), and echo back the captured note with its item count before revising
   (defect 12). `--reject` and `--directives` on the command line are unchanged.

### User Story 3 — Gaps are angles, never claims (Phase 1)

**Acceptance**
1. Remove the "concept/awareness" instruction from `prompts.py`; the master `_note` line is
   removed by hand (not by code — US7-1 is Phase 3). New rule in the prompts only: a gap is
   covered only by a fact already in the master (including `optional_bullets` / `optional_roles`),
   anchored on the role that had it; otherwise it stays uncovered. Never hedge ("awareness",
   "concept", "familiarity", "exposure to").
2. `review.json` gains `uncovered_gaps`: gaps the CV deliberately does not address (material for
   the cover letter or interview prep, not the CV).
3. `BANNED_PHRASES` (generic, tracked) extended with the hedges and stock filler seen in this run:
   "awareness", "(concept", "sense of urgency", "builder culture", "entrepreneurial spirit",
   "demonstrating strong", "fast-paced", "startup-like". Final list settled at clarify.

### User Story 4 — Lint extensions (Phase 1)

| id | Rule | Retryable |
|----|------|-----------|
| `spaced_dash` | No ` – ` or ` - ` between words in profile, competencies, bullets. Allowed in `dates`, role `title`, `sub`, education | yes |
| `unsupported_terms` | Each ATS keyword (`requirements.ats_keywords`) and each competency item present in the CV must appear in the master's **fact fields** (case-insensitive, light normalisation; excludes `_note` and metadata). Catches "on-chain asset migration", "staking", "tokenization" | yes |
| `jd_echo` | No 5-word shingle shared between a CV text field and the job description, unless the shingle is also in the master | **Phase 2** (deferred) |
| `notes_applied` | See US2-4 | yes |
| `banned_phrases` | Extended to the union of `lint_config.BANNED_PHRASES` and the per-thread `thread_ban_list` (US2-3) | yes |

Each check gets a unit test seeded with the exact defect strings from this run.
Personal data (master-derived allowlists) stays out of the repo, as in spec 036.

### User Story 4b — Critique notes are a checklist too (Phase 1)

**Acceptance**
1. Each quoted span in a `self_critique.factuality_violations` entry (double quotes `"…"` or
   `« … »`, never `notes`/`coverage`) produces a `remove "X"` item in `note_items` (source
   `critique`) **only when it matches the CV verbatim after normalisation** (case, whitespace,
   `&`↔`and`, quote style); otherwise it is recorded `unverified` and shown to the reviewer.
   Applied items join the per-thread ban list (defect 15).
2. An `open` critique item fails `notes_applied` like a human note.
3. `notes_checklist` in `review.json` shows the source of each item (`reject` / `critique`).

### User Story 4c — Unsupported claims in prose (Phase 1)

**Acceptance**
1. `unsupported_terms` also scans `profile` and `title` **token-level** (no noun-phrase parser):
   flag when a content word from `requirements.ats_keywords` or `fit_analysis.gaps` has a stem that
   appears in the CV text and in **no master fact field** (defect 16). Matching uses a **light
   in-house stemmer** (no new dependency).
2. The stop-list lives in `lint_config.py` and must cover `"customer"`, `"success"`,
   `"partnership"` (plus generic heads settled at plan time). Seed with "entity-matching",
   "subscription & checkout", "Customer Success partnership". No synonym map.

### User Story 5 — Self-critique must show its evidence (Phase 2)

**Acceptance**
1. `self_critique` receives the notes checklist and `uncovered_gaps`, and must return, for every
   claim in `profile` and `competencies`, the role bullet or master field that supports it.
2. A claim with no support, or a generalisation contradicted by a bullet (e.g. "teams of 5 in
   every PM role" vs "squad of 8"), sets `needs_revision=true`.
3. An empty `coverage` list is invalid output and counts as `needs_revision=true` (bounded by the
   existing limit, so no infinite loop).

### User Story 6 — Separate budgets for automatic and human revisions (Phase 2; US6-4/6-5 warnings in Phase 1)

**Acceptance**
1. Human rejects no longer consume `REVISION_LIMIT`; they are counted by `reject_count`.
2. Each human reject resets the automatic budget for that pass (lint + critique retries).
3. Verify first whether defect 7 is real; if not, document and close this story.
4. **(Phase 1)** Defect 14 confirms it is real for `em_dash`. A CV with `lint_ok: false` reaching
   Gate 2 is shown with a prominent warning listing the failed checks, `review.json` carries the
   list of failed lint checks (`failed_lint`), and the `--auto` result line carries `warn=failed_lint`.
5. **(Phase 1)** Same for an unresolved critique (defect 17): if the last `critique.needs_revision`
   is true, `review.json` gains `critique_unresolved: true` with the open notes, the `--auto` result
   line keeps `review` as the first token and appends the flag **last**
   (`CV_AGENT_RESULT review <path> <thread_id> warn=critique_unresolved`), and interactive Gate 2
   shows the warning. (When lint also fails, `warn=failed_lint` appears too — see US6-4.)

### User Story 7 — The master holds facts, not phrasing (Phase 3)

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

### User Story 8 — Master versioning and traceability (Phase 3)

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
- **FR-003** "concept/awareness" removed from `prompts.py`; the master `_note` line removed by hand; new gap rule in the prompts only per US3 (Phase 1).
- **FR-004** `spaced_dash`, `unsupported_terms`, `notes_applied`, and the extended `banned_phrases` in `lint.py` (Phase 1); `jd_echo` in Phase 2; config in `lint_config.py`.
- **FR-005** `review.json` gains `revision_diff`, `notes_checklist`, `uncovered_gaps`, `user_directives`; still ≤ 20 KB.
- **FR-006** Self-critique evidence contract per US5.
- **FR-007** Budget split per US6 (after verification).
- **FR-008** Master data fixes (outside the repo, done with the user in chat, not by Claude Code,
  after the master is committed per US8): Accenture budget = €3.5M (master error — fix by hand
  with T008; Geniac £ amounts correct); no DAO governance fact (Jean is not active in it); remove
  the Leadership competency line; job-agent described by stable facts (what it does, stack, in
  production, "open source" only if the repo is public), no scraper count; competencies as
  keyword lists; `_note` removed once US7-1 has landed.
- **FR-009** `file_and_record`, `publish`, scorer, DB schema unchanged. Interactive mode unchanged
  except multi-line input (US2-5) and the failed-lint / unresolved-critique warning at Gate 2
  (US6-4/US6-5, Phase 1).
- **FR-010** `_note` out of `MASTER_ANCHOR`, rules mapped into prompts (US7-1).
- **FR-011** `master_verbatim` lint (US7-2) and `master_check` validator (US7-3).
- **FR-012** Master versioning, write guard test, `user_directives` in `review.json` (US8).
- **FR-013** Seed `unsupported_terms` (US4) and the US5 evidence tests with the Overstory strings:
  "geospatial-adjacent", "ML-powered product delivery".
- **FR-014** Critique notes feed `note_items` with source `critique` (US4b).
- **FR-015** `unsupported_terms` extended to `profile` and `title` with stem matching (US4c).
- **FR-016** (Phase 1) `critique_unresolved` flag + failed-lint list in `review.json`, Gate 2 warning, and the `warn=…` result-line flag(s) — `warn=failed_lint` and `warn=critique_unresolved` (US6-4/US6-5).
- **FR-017** Seed tests with the Jobgether strings (defects 15–16).

- **FR-018** (Phase 1b) Deterministic selection + assembly of roles/bullets/competencies/education
  from the master; LLM writes `title` + `profile` only (US9-1..3).
- **FR-019** (Phase 1b) `verbatim_from_master` invariant lint, hard fail (US9-4).
- **FR-020** (Phase 1b) Notes mapped to (de)selection; `selection` block in `review.json` (US9-6, US9-7).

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
  `critique_unresolved: true` and the `warn=critique_unresolved` result-line flag.

- **SC-009** (Phase 1b) Replay Jobgether (`14e26a4c64ffddf932a9`) in `--auto`: `verbatim_from_master`
  passes (no competency or bullet text absent from the master); none of "subscription", "checkout",
  "entity resolution", "entity-matching", "Customer Success" appears anywhere in the CV; the CV fits
  the page limit. Then replay Hivemind (SC-001) and one fresh posting, and Jean rates the
  result ship / small patch / rewrite.

## Open questions (for `/speckit.clarify`)

Resolved in Clarifications: Q1, Q2, Q4, Q5, Q9, Q11, Q12, Q13, Q14, Q15, Q16. Deferred: Q3, Q6, Q7, Q8, Q10.

1. **[resolved]** Accenture budget is €3.5M (a master error; fixed by hand with T008).
2. **[resolved]** No DAO governance fact — Jean is not really active in it.
3. **[deferred]** `jd_echo`: retryable or informational? Shingle size 5 or 6?
4. **[resolved]** `unsupported_terms`: fact fields only (exclude `_note`).
5. **[resolved]** Note splitting: lines, and sentences when a single paragraph.
6. **[deferred]** `master_verbatim`: threshold N, and does it also cover the CV `title`?
7. **[deferred]** Master versioning: `.cv_pipeline/` git only, or also a private remote?
8. **[deferred]** `master_check`: hard-fail the agent run on findings, or warn only?
9. **[resolved]** Repo is public → "open source" is a valid master fact.
10. **[deferred]** Merge order with US3 — moot for Phase 1 (US3 prompts-only, US7 in Phase 3).
11. **[resolved]** US4b: deterministic extraction from `factuality_violations` only.
12. **[resolved]** US4c: token-level stem matching + stop-list, no synonym map.
13. **[resolved]** `review-warn`: keep `review`, flag(s) last — `warn=failed_lint` / `warn=critique_unresolved`.
14. **[resolved]** US9: deterministic stem-overlap scoring (no LLM selection).
15. **[resolved]** US9: bullets 5 (current) / 4 / 4 / 2 (older); 4–6 competency groups.
16. **[resolved]** US9: verbatim for now; revisit an opt-in light re-angle later.
