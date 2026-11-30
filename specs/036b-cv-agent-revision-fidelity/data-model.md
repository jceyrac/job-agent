# Data Model — 036b Phase 1

All structures are in-memory LangGraph state or `review.json` — no DB.

## `note_items` (US2, US4b) — the checklist form of today's `refine_notes`

```python
note_items: list[dict]   # {"text": str, "status": "open"|"applied"|"unverified", "source": "reject"|"critique"}
```

- Split from `--reject` notes: one per line, or per sentence when a single paragraph (Q5).
- `source` distinguishes a human reject vs the critique (US4b).
- Accumulated across passes (never reset) — this replaces the flat `refine_notes`
  accumulation in `approval_gate`/`tailor_cv`; `reject_count` still counts human rejects.

## `thread_ban_list` (US2-3, US4b)

```python
thread_ban_list: list[str]   # per-thread runtime state, distinct from lint_config.BANNED_PHRASES
```

- Every string a note removes (verified `applied`) joins the list.
- Checked by the existing `banned_phrases` lint (`_check_banned_phrases` in `lint.py`), now
  extended to the union of `lint_config.BANNED_PHRASES` **and** `thread_ban_list`, and marked
  retryable (defect 3).

## `review.json` additions (US1/US2/US3/US6-4/US6-5; still ≤ 20 KB, SC-004)

```json
{
  "revision_diff":   [{"path": "roles[3].bullets[0]", "before": "...", "after": "..."}],
  "notes_checklist": [{"text": "...", "status": "open", "source": "reject"}],
  "uncovered_gaps":  ["..."],
  "failed_lint":     ["em_dash", "..."],
  "critique_unresolved": true
}
```

- `revision_diff` — US1; one entry per changed text field since the previous pass.
- `notes_checklist` — US2/US4b; mirrors `note_items`.
- `uncovered_gaps` — US3; gaps deliberately left uncovered (for cover letter / interview prep).
- `failed_lint` — US6-4 (Phase 1); list of failed lint ids when Gate 2 shows a failing CV.
- `critique_unresolved` — US6-5 (Phase 1); `true` when the last `critique.needs_revision` is true, with the open notes.
- (`user_directives` is Phase 3.)

## Lint rule contract (US4, US4c)

Each check returns the existing `{"id", "status", "detail"}` shape (`lint.py`). New ids:

| id | matches | retryable |
|----|---------|-----------|
| `spaced_dash` | ` – ` / ` - ` in profile, competencies, bullets (allowed in dates, role title/sub, education) | yes |
| `unsupported_terms` | ATS-keyword/gap content word whose stem is in CV `profile`/`title` and in **no master fact field** | yes |
| `notes_applied` | any `note_items` entry with `status == "open"` | yes |
| `banned_phrases` | any `lint_config.BANNED_PHRASES` or `thread_ban_list` phrase present in CV text (existing `_check_banned_phrases`, extended) | yes |

Added to `RETRYABLE_LINT_IDS` in `lint_config.py`.

## Critique JSON (US4b) — shape unchanged

`self_critique` keeps returning `needs_revision`, `notes`, `coverage`,
`factuality_violations`. The only change: the critique prompt instructs quoting
exact CV strings with `"…"` or `« … »` inside `factuality_violations` entries,
and the verifier reads those spans only.
