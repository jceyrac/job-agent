# Data model: Master CV (spec 052)

User space (Constitution X): every row is keyed by `user_id`; nothing on `jobs` or `companies`.

## Table `master_cv_versions` (new, expand)

| Column | Type | Notes |
|---|---|---|
| `user_id` | TEXT NOT NULL | the user seam (`JobStorage(user_id=...)`) |
| `version` | INTEGER NOT NULL | 1, 2, 3... per user; gapless; **current = MAX(version)** |
| `content` | TEXT NOT NULL | canonical JSON of the v2 content (below) |
| `content_sha256` | TEXT NOT NULL | hash of the canonical content; used for the no-op save check |
| `export_sha256` | TEXT NOT NULL | hash of `to_legacy(content)` canonical bytes; compared with the exported file |
| `size_bytes` | INTEGER NOT NULL | for logs and the history list |
| `author` | TEXT NOT NULL | `app` (web identity) \| `cli` (`scripts/master_cv.py` running in the container, **not** a token) \| `migration` (the import); server-set, never client-supplied |
| `based_on` | INTEGER | the version the save started from (NULL for version 1) |
| `summary` | TEXT NOT NULL | one line, computed deterministically from the diff (no LLM) |
| `created_at` | TEXT NOT NULL | ISO 8601 UTC |

`PRIMARY KEY (user_id, version)`. Rows are never updated or deleted by the application (immutability, FR-002). No separate "current pointer" table: a single source for the current version removes a place where the pointer and the rows can disagree.

## Column `job_applications.master_version` (new, nullable, expand)

The master version the application's CV was built from (FR-006). `NULL` for applications made before this feature. Written through the existing application write (additive optional field), never changed by a later master edit.

## Content v2 (the stored and API shape)

```text
MasterCV
  title: str                      # one base title (clarification)
  profile: str
  notes: str                      # was `_note`; collapsed in the UI
  contact_profile: "CH" | "FR"    # read-only in the app; was `contact`
  relocation: str
  filename: str
  photo: str
  competencies: [ {id, label, text} ]            # at most 10
  roles: [ Role ]                                # "use": always
  optional_roles: [ Role ]                       # "use": if relevant
  education: [ {id, label, text} ]               # always
  optional_education: [ {id, label, text} ]
  languages: [ {id, label, text} ]
  interests: [ {id, label, text} ]
Role
  id: str
  title: str
  dates: str                      # "[Mon ]YYYY – [Mon ]YYYY" or "[Mon ]YYYY – Present"
  sub: str                        # employer and location
  bullets: [ {id, text, use: "always" | "if_relevant"} ]
```

- `to_legacy(content)`: roles keep `bullets` = the `always` bullets in order; `optional_bullets[role.title]` = the `if_relevant` bullets of that role (key omitted when empty, same as the file); `competencies`/`education`/`languages`/`interests` become `[label, text]` pairs; `notes` → `_note`; `contact_profile` → `contact`. Key order follows the file.
- `from_legacy(file)`: the inverse, run once by the migration. Optional bullets are attached to the role whose `title` equals the key (all 5 real keys match a role); a key with no matching role is a migration **error** listing the key name (no silent loss).
- Open-world fields: unknown top-level keys of the file are preserved in an `extra` object so the round trip never drops data (`to_legacy` re-emits them).

## Validation rules (FR-005) - `core/master_cv.py::validate`

| Field | Rule | Message style |
|---|---|---|
| `title`, `profile` | required, non-empty | "The profile is empty." |
| `roles` | at least 1; each `title`, `dates`, `sub` required | "Role 2: the dates are empty." |
| `dates` | `[Mon ]YYYY – [Mon ]YYYY` or `[Mon ]YYYY – Present` (month optional, en dash) | "Role 2: dates should look like 'Jan 2021 – Sep 2021', '2021 – 2022' or 'Jan 2024 – Present' (month optional)." |
| `competencies` | 1 to 10 entries; label and text non-empty | "At most 10 competencies (you have 11)." |
| `interests` | at least 1 | mirrors lint `interests_present` |
| text fields | no banned phrase (`lint_config.BANNED_PHRASES`) | "This wording is banned: ..." (names the phrase from the config, not the user's text) |
| profile, competencies, bullets | not checked on save (PO 2026-12-15); the lint's `spaced_dash` ignores exact master strings and still checks the LLM-written title and profile | none |
| **em dash** (U+2014) | **refused** in every field the lint checks (title, profile, competencies, role title/dates/sub/bullets, education); en dash in dates is fine; `lint.py` is unchanged (research R1) | "Remove the long dash from this line." |
| ids | unique within the document; server fills missing ids | - |

Errors are `{path, message}` with a JSON-pointer-like `path` (`roles[1].dates`). The submitted text is never echoed.

## State and transitions

```text
(no master) --migration--> v1 --save(based_on=1)--> v2 --save(based_on=2)--> v3 ...
save(based_on=N) while MAX(version) > N  -> 409 conflict (nothing written)
save with content identical to MAX(version) -> 200, no new version (no-op), tested BEFORE the conflict (S4)
```

A run pins `master_version` at its start (research R5); the application stores it.

## Summary line (FR-011)

Deterministic diff by id: "Role 'X': 1 bullet edited, 1 added", "Competencies: 1 added", "Title changed", "Notes edited". At most 120 chars; **names and counts only for sections, never the new text of a bullet** (the summary is stored and listed, and must stay safe to log).

## Migration (FR-008)

0. **Refuses if the user already has any version** (no second v1) and requires a fresh DB backup (S1).
1. `from_legacy(<file bytes>)` → content v2; `validate` runs in **import mode** (S3): non-blocking, and it **prints the count per rule** that the legacy master would fail on save (today's master: 0 for each), so the PO knows before the first edit; blocking errors only for structural problems such as an orphan optional-bullet key.
2. Insert as version 1, `author="migration"`, `based_on=NULL`.
3. Parity: `to_legacy(content)` canonical bytes' SHA-256 must equal the original file's SHA-256 (or, for a non-canonical hand file, parsed-JSON equality plus the recorded export hash). The script prints sizes, counts per section, hashes and PASS/FAIL, never text.
