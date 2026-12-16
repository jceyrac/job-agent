# 054 addition: revision notes become explicit overrides (plan, awaiting the PO's go)

Status: PLAN ONLY. Nothing below is built. Raised by the staging check on one job (4 versions, 3 revisions).

## Diagnosis (read-only, staging)

- **The notes arrive.** The approval answer is `{"approved": false, "approval_notes": <text>}`, the same shape and key as the CLI. In the graph they become `note_items` (status `open`, source `reject`), and the tailor step shows them to the LLM as "Open notes". Evidence: every revision changed the PDF (4 different sha256) and the profile text, and `revision_diff` is present.
- **Why nothing visible happened.**
  1. The only deterministic note handling is `remove "X"` / `drop "X"` / `no "X"` with a quoted phrase, and it removes bullets and competencies containing X. It cannot remove a role, add a named item, or reorder. "Delete the business of fashion experience" matches no pattern, so it becomes `unverified` after one pass and is dropped without a word.
  2. Selection (`select_cv`) never sees free text. Roles, bullets, competencies and order were identical in all 4 versions.
  3. The profile prompt demands "3-5 sentences". "Shorten to one line" competes with it and loses: profile length 767, 757, 756, 778 characters. Two revisions also introduced an em dash (lint fail).
  4. The owner is never told which note was applied.

## Proposal

1. **Note intents (new `core/cv_agent/overrides.py`, pure).** Each line of a revision note is turned into one closed-vocabulary intent:
   `exclude_role | include_role | exclude_bullet | exclude_competency | include_optional | move_role | shorten_profile | shorten_title | other`.
   First by rules (English and French verbs: remove, delete, drop, supprime, retire, add, include, ajoute, move, put first, shorten, raccourcis). Lines the rules do not match go to one small LLM call that may only choose an op and name a target phrase from the owner's own words (closed JSON, no content written).
2. **Deterministic resolution.** The target phrase is matched against the master's role titles, companies, bullets, competencies and optional items by normalised token overlap. Exactly one match above a threshold resolves. Zero or several: the note is `ambiguous` or `not_found` with candidate names, never guessed.
3. **Selection overrides.** `select_cv` gains an optional `overrides` argument (excluded roles and bullets, included optional items, role order). With no overrides its output is byte-identical to today. Overrides accumulate over the run's revisions (later wins; "add it back" undoes a removal). Moving roles may not break the existing `current_role_first` check: such a note is `not applied` with that reason.
4. **Text notes.** `shorten_profile` / `shorten_title` map to an explicit limit (one line = 1 sentence, about 30 words; N lines = about 15 words per line) that replaces the "3-5 sentences" rule for that pass, are checked by a new lint check, and trigger one retry. The prompt states that the owner's notes override length and format rules. The em-dash rule stays.
5. **Nothing silent.** Every note ends as `applied`, `not applied` (with the reason in plain words), `ambiguous` (with candidates) or `not understood`. The list is stored in the version summary (`summary.notes`, no schema change) and shown in "What changed" under "Your notes", with a count line on the Review screen ("1 of 3 notes not applied"). The Revise sheet keeps "One change per line".
6. **LLM stays prose only (Constitution IV).** The LLM never picks ids or edits selection; resolution and selection are deterministic and tested.

## Files and tests (tests first)

- New: `core/cv_agent/overrides.py`, `tests/test_cv_overrides.py` (parser rules EN/FR, resolution unique/ambiguous/none, accumulation, undo, role-order guard, no-override identity of `select_cv`).
- Touched: `core/cv_agent/select.py` (optional argument), `core/cv_agent/nodes.py` (tailor step passes overrides; note verification fills the per-note result), `core/cv_agent/lint.py` (profile length check), `core/cv_agent/prompts.py` (notes priority line), `core/cv_summary.py` (`notes`), web `review.ts` and `ReviewPage.tsx` (Your notes list, count line), tests for each.
- A replay test on a synthetic master reproduces this case: "delete <role>" removes the role in the next version; "shorten to one line" yields one sentence.
- Estimate: about 8 tasks, 1 to 1.5 days.

## Decisions needed from the PO

1. **Waive the "no diff" rule for `select.py`, `nodes.py` and `lint.py`** (T057 says these four stay identical to main; `graph.py` stays untouched). The change is additive and the CLI is unaffected when no overrides are given. Recommendation: yes, with a test that the CLI path output is identical. The alternative (a wrapper outside these files) cannot change selection.
2. **LLM fallback for lines the rules miss.** Recommendation: yes, closed vocabulary, as above. Without it, anything phrased unusually becomes "not understood".
3. **Reordering.** Recommendation: support moving roles only while the current role stays first, and reordering competencies freely; anything else is reported as not applied with the reason.
4. **Ship in this release or next.** Recommendation: this release; the Revise feature is only half useful without it.
