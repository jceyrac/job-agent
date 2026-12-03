---
feature: 036b-cv-agent-revision-fidelity
agent: evals
stage: gate
verdict: approve (round 2, 46e821f)
confidence: high
skills_used: [team-protocol, speckit-clarify (read during clarify review)]
---
## Summary (≤5 lines)
Phase 1 pre-implementation gate (plan.md, tasks.md, data-model.md at 9364cc9).
Scope, phasing, non-goals and Constitution Check are sound; no frozen file touched
(CLAUDE.md "NEVER modify" list has no `core/cv_agent/` file). Four should-fix items,
two of them block the definition of done: SC-008's fallback depends on Phase 2 work,
and "revision mode" is undefined for critique-driven passes. Fix in tasks.md, then pass.

## Findings

### Blocking
1. **SC-008 cannot pass via its fallback in Phase 1.** SC-008 allows "or `critique_unresolved: true`
   + `review-warn`", but that is US6-5 (Phase 2). Phase 1 also adds 3 retryable checks
   (`unsupported_terms`, `notes_applied`, thread ban list) to the single shared budget
   (`nodes.py` `route_after_lint` / `route_after_critique`, one `revision_count`,
   `REVISION_LIMIT = 3`), so budget exhaustion becomes *more* likely, and exhaustion ends in
   `publish` → Gate 2 silently (defect 14). Fix: pull **US6-4 + US6-5 warnings only**
   (not the budget split) into Phase 1: `critique_unresolved` + failed-lint list in
   `review.json`, warning at Gate 2, flag on the result line per the deferred Q13 note
   (`review <path> <thread_id> warn=...`).
2. **"Revision mode" undefined (T009).** US1 says "reject or lint retry"; but
   `route_after_critique` also loops to `tailor_cv`, and defect 15 is exactly critique-driven
   passes regenerating from the master. Define revision mode = **any `tailor_cv` pass with a
   prior `cv_content`** (reject, lint retry, critique retry), and test all three entries.

### Should-fix
3. **`banned_phrases` name collision.** `lint.py:185` `_check_banned_phrases` already exists
   (config list, not in `RETRYABLE_LINT_IDS`). data-model.md lists `banned_phrases` as a
   *new* lint id and reuses the name for the state field. Rename the state field
   (e.g. `thread_ban_list`), extend the existing check to the union, and state explicitly
   whether config phrases become retryable (behaviour change for spec 036).
4. **Regression tests must fail first.** T005/T016 come after the code. Reorder so each
   story starts with its seeded test (Jobgether/Hivemind/Overstory strings) and record that
   it fails on the current code.

### Nice-to-have
5. Q11 "gate the revise on ≥1 verified span": plan says "captured in the spec"; mark it
   explicitly **deferred** (and, if done later, scope it to the `factuality_violations`
   trigger only, never `notes`).
6. T008 (manual `_note` edit): copy `cv_data_master.json` aside first; versioning is Phase 3.

## Needs PO decision
- Pull US6-4/US6-5 warnings into Phase 1? · yes / no · **recommend yes** (small, makes SC-008 achievable).
- Make config `BANNED_PHRASES` retryable? · yes / no · recommend yes (deterministic, cheap fix).

## Hand-offs
- to main session (Claude Code) · apply findings 1–5 to tasks.md / data-model.md · before `/speckit.implement`.

## Skill proposals
none

---
## Round 2 — 2026-11-30 (46e821f) · verdict: approve
All six round-1 findings verified in spec.md / data-model.md / tasks.md: US6-4/6-5 warnings in
Phase 1 (T017–T018), revision mode defined for reject / lint / critique retry (spec §US1, T009),
`thread_ban_list` + extended `_check_banned_phrases` retryable, test-first per story, Q11 gate
deferred, master copy before T008. Gate passes for `/speckit.implement`.

Nits (fix during implementation, non-blocking):
- spec.md SC-008 still says "`review-warn` status"; should read the `warn=critique_unresolved` flag.
- spec.md Clarifications still lists Q13 as "deferred", but the format is now built in Phase 1.
- plan.md not updated (summary/scope omit the US6 warnings). Refresh it, or note that tasks.md is authoritative.
- Result-line flag only covers `critique_unresolved`; consider also `warn=failed_lint` so `--auto` surfaces a failing lint without opening review.json.

Pending outside the gate: Q2 (DAO governance fact) is needed for the SC-001 replay (T021).

---
## Post-implementation — 2026-11-30 (0246f98) · verdict: REVISE (before T021 replays)
ruff clean, 821 tests green, scope surgical (core/cv_agent + tests). Test-first evidence is weak:
the only pre-fix failure recorded is a collection error (`ModuleNotFoundError: core.cv_agent.notes`),
not one failing assertion per story. Accepted for Phase 1, but tighten next phase.

Empirical check (no LLM): ran `_check_unsupported_terms` and `_check_spaced_dash` on the 14
historical runs in `data/cv_outputs/` against the real master.

### Blocking
1. **`unsupported_terms` has very low precision.** It fails 13/14 historical CVs, mostly on
   generic words: strategy, saas, metrics, research, requirements, go, use, case, based, value,
   view, off, growth, execution, quality. The approved Hivemind CV fails it (chain, go, metrics,
   requirements, research, saas, strategy), so **SC-002 fails**. As a retryable check, it would burn
   the revision budget on every run and end with `warn=failed_lint`, paying LLM tokens for nothing.
   Causes: (a) scans role bullets (`_iter_prose_text` → `_iter_claim_text` includes bullets),
   while the spec says profile/title/competencies; bullets are master-anchored; (b) single-word
   targets from every ATS keyword/gap with a stop-list of ~15 PM words; (c) the stemmer is asymmetric:
   tokenized→"tokeniz" vs tokenization→"tokenization", staking→"stak" vs stake→"stake",
   services→"servic" vs service→"service" (false negatives *and* false positives).
   Fix: restrict to profile/title/competencies; normalise -ization/-isation/-ize/-ise/-ing/-ed/-e
   to a shared root; calibrate the stop-list on these 14 runs (Jean labels each flag true/false)
   until the approved CVs pass; **until calibrated, make `unsupported_terms` informational**
   (remove from `RETRYABLE_LINT_IDS`). Add the 14-run corpus check as a test fixture (data
   kept outside the repo, as for the master).

### Should-fix
2. **`spaced_dash` fails 12/14**, largely inherited from the master itself (3 claim fields have
   ` – `, e.g. "end to end – the market's first B2B API –"). Retryable is fine (prose can be fixed),
   but fix the master too, together with T008/Q1 (by hand), or every run spends a retry on it.
3. `master_facts_text` = `json.dumps` of a **denylist** (`_note`, `photo`, `relocation`) → JSON
   key names ("profile", "title", "roles"…) and any future metadata key count as facts. Use an
   allowlist of fact fields (Q4: profile, competencies, roles, optional_*, education), values only.

Re-run this check after the fix; then T021 replays.

---
## Post-impl round 2 — 2026-11-30 (c99b45b) · verdict: code fixes OK, calibration approach to change
Verified independently: prose-only scan, symmetric stemmer, fact-field allowlist and
informational status are in the code; flags on the 16-run corpus are unchanged because every
flagged word already came from profile/competencies (not bullets). Remaining problem is the design
of the stop-list: hand-labelling 15 runs fits these JDs only, and every new posting brings new
generic words (strategy, growth, quality, use, case, go, off, view…).
Recommend: replace the hand-grown stop-list with a **common-English frequency list** (top ~10k
words, public data committed as a file, no runtime dependency) + the existing PM stop-list. Only
rare/domain words remain (saas, okrs, sql, figma, stablecoin, vaults, guardrails, observability…),
which Jean labels: missing master fact (add to master) vs invented claim. Then retryable again.
