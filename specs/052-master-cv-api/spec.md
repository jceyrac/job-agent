# Feature Specification: Master CV behind the API (prerequisite for R2)

**Feature Branch**: `052-master-cv-api` (to be created from `main` by Claude Code)

**Created**: 2026-12-14

**Status**: Draft (written in claude.ai, not yet clarified)

**Input**: PRD `docs/prd-web-front.md`, Trello card "Spec: Master CV behind the API (before R2)". Approved mockups: `MasterCV` and `MasterCV-Role` (046 canvas, approved 2026-12-03). The PO wants to review and edit the master CV information the CV agent uses, because the agent's decisions depend on it.

## Context (verified against source, `main` @ `e1f26cf`, 2026-12-14)

### What exists
- **Storage:** the master CV is a JSON file outside the repo: `CV_PIPELINE_DIR/cv_data_master.json` (`core/paths.py`; default `../.cv_pipeline`, env-overridable on prod). A manual backup sits next to it (`cv_data_master.backup-2026-11-30.json`). It is not in the database and has no history.
- **Shape (keys):** `_note` (free text, ~2.7k chars), `contact` (profile code), `relocation`, `filename`, `photo`, `title`, `profile`, `competencies` (7 groups), `roles` (6: `title`, `dates`, `sub`, `bullets`), `optional_roles` (3, same shape), `optional_bullets` (object keyed **by role title**), `education` (3), `optional_education` (1), `languages` (4), `interests` (2).
- **Readers:** `core/cv_agent/renderer.py::load_master()` (render), `select.py::select_cv()` (deterministic selection, spec 036b: roles and bullets copied verbatim, scored), `nodes.py` (master injected into the prompt as the factual anchor), `lint.py` (facts and roles must match the master), `lint_config.py` (a sidecar next to the master, never committed).
- **Writers:** none in the app. The PO edits the file by hand.
- **Contact details** (address, phone) are not in the master: it only stores the CH/FR profile code; the details live in the render harness. Out of scope here.
- **API:** no master-CV endpoint. Identity scopes `read:me`, `write:me` exist (046).

### Rules that apply
- Constitution IV: structure is deterministic; the LLM never edits the master. Principle X: the master is **user space** (one per user), not catalogue. Principle VII: personal data, tailnet only, least privilege, never logged in full. Principle XI: progressive migration, flag, rollback; the agent must keep working at every step.
- Spec 036b "select, don't write": the agent copies roles and bullets word for word; the master is the factual source of truth.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — See the master CV in the app (Priority: P1)
On my phone I open More › Master CV and see what the agent builds every CV from: base title and profile, competencies, roles (always / optional) with their bullets (always / if relevant), education, languages, interests, and which contact profile applies.

**Independent Test**: The screen shows exactly the content of the current master, section by section, matching the approved `MasterCV` mockup.

**Acceptance Scenarios**:
1. **Given** the current master, **When** I open Master CV, **Then** every section and count matches the source (e.g. "6 roles + 3 optional", "7 competencies").
2. **Given** a role with optional bullets, **When** I open it, **Then** I see which bullets are "Always" and which are "If relevant".

### User Story 2 — Edit a role and its bullets (Priority: P1)
I open a role, fix a bullet, add one, mark one "If relevant", change whether the role is used "In every CV" or "Only if relevant", and save. The next CV the agent prepares uses the new version; CVs already made keep theirs.

**Independent Test**: Edit one bullet and save → the next agent run's selection contains the new wording; a CV prepared before the edit is unchanged.

**Acceptance Scenarios**:
1. **Given** a role, **When** I edit a bullet and save, **Then** the change is stored as a new version of the master, with date and author.
2. **Given** an edit in progress, **When** someone else (or another tab, or a manual edit) saved a newer version meanwhile, **Then** my save is refused with a clear message, and nothing is overwritten.
3. **Given** I rename a role, **When** I save, **Then** its optional bullets stay attached to it (they are not lost or orphaned).
4. **Given** a field the validation rules forbid (e.g. an em dash, a date in the wrong format, an empty required field, more than 10 competencies), **When** I save, **Then** I see the problem in plain words and nothing is saved.

### User Story 3 — Edit the other sections (Priority: P2)
I edit the base title and profile, the competencies, education, languages, interests and the notes for the agent, with the same save, version and validation rules.

### User Story 4 — The agent reads the master from the new source (Priority: P1)
The CV agent, its selection, prompt anchor and lint read the master through the same single source as the app, so what I see is exactly what the agent uses.

**Independent Test**: A CV prepared after the switch is byte-identical to one prepared before it from the same master (parity), and an edit made in the app shows up in the next CV.

### User Story 5 — Version history (Priority: P2)
I see the list of saved versions (date, author, what changed in one line). Restoring an older version comes later.

### Edge Cases
- The master file is edited by hand on disk during the transition: the system detects that the file and the stored version differ and refuses to silently pick one.
- A CV in preparation while the master changes: it finishes with the version it started with (the version is recorded on the application).
- An empty or invalid master: the agent stops with a clear error instead of producing a CV from partial data.
- Very long text (the `_note` field): accepted, displayed collapsed.

## Requirements *(mandatory)*

### Functional Requirements
- **FR-001**: There is one source of truth for the master CV per user, read by the app and by every CV-agent reader (render, selection, prompt anchor, lint).
- **FR-002**: Every save creates a new, immutable version (content, timestamp, author: "app", "cli" or "migration"). Earlier versions are kept.
- **FR-003**: A save names the version it was based on; if a newer version exists, the save is refused (no silent overwrite).
- **FR-004**: Roles, bullets, optional roles and education entries have stable identifiers, so renaming a role keeps its optional bullets attached. The current "optional bullets keyed by role title" link is replaced by these identifiers in the migration, with no content loss.
- **FR-005**: Saves are validated deterministically with the same rules the CV lint applies to master content (em dash, required fields, list sizes) plus a date rule: `[Mon ]YYYY – [Mon ]YYYY` or `[Mon ]YYYY – Present` (the month is optional on either side, en dash). The competencies list holds at most 10 entries. A spaced hyphen or en dash between words is **not** checked on save (PO, 2026-12-15: a style recommendation, not a rule); so that master text never fails the agent's lint, `lint._check_spaced_dash` ignores exact master strings and keeps checking the LLM-written title and profile. The CV lint is otherwise unchanged. Errors are returned in plain words, per field.
- **FR-006**: Each prepared CV records the master version it was built from; existing CVs are never changed by a later edit.
- **FR-007**: Read requires `read:me`, write requires `write:me`; both only on the tailnet; master content is never written to logs (only ids, sizes, version numbers).
- **FR-008**: A one-time migration imports the current master file as version 1, with a byte-level parity check (the migrated master, exported back to the file format, equals the original apart from the new identifiers).
- **FR-009**: During the transition, the file remains available as a read-only export of the current version (for the render harness and as a fallback), and a switch decides whether the agent reads the new source or the file, changeable without a redeploy.
- **FR-010**: The app shows the Master CV and Edit-role screens as in the approved mockups, behind the existing `web_actions_enabled` switch for editing.
- **FR-011**: Version history lists versions with date, author and a one-line summary of what changed. (Restoring an older version is out of scope for now.)

### Key Entities
- **Master CV**: one per user; current version pointer.
- **Master CV version**: immutable content + metadata (based-on version, author, created at, change summary).
- **Role / bullet / education entry**: items with stable ids, a "use" flag (always / if relevant) and their text.

### Out of scope
- Contact details (address, phone) and the CH/FR profile rule (spec 038): shown read-only.
- Editing the lint sidecar.
- Any LLM suggestion for the master ("improve this bullet"): later, if ever.
- R2 itself (Prepare from the app, Application workspace).
- Restoring an older master version (later).

## Success Criteria *(mandatory)*
- **SC-001**: A CV prepared after the switch from the migrated master is identical to one prepared from the original file (parity on the selection and the rendered data file).
- **SC-002**: An edit saved in the app is used by the next CV the agent prepares, with no manual step.
- **SC-003**: No save ever overwrites a newer version (tested concurrently).
- **SC-004**: The PO can fix a bullet on the phone in under 1 minute.
- **SC-005**: Zero failing accessibility audits on the new screens (light/dark, mobile/desktop).
- **SC-006**: The nightly run, tracker smoke, parity and FELFEL/Lausanne stay green.

## Assumptions
- Single user (Jean Claude); the `user_id` seam is kept.
- Storage choice (database table vs versioned files) is a plan decision for the cto; the spec only requires versions, stable ids, concurrency safety and a single source.
- On prod, the master file's location comes from `CV_PIPELINE_DIR`; the plan verifies where it is on verva and that the agent container can read it.

## Clarifications

### Session 2026-12-14 (PO, in claude.ai)
- Q: Edit the notes for the agent (`_note`) in the app? → A: Yes, editable, shown collapsed (US3).
- Q: Version history and restore now? → A: List now, restore later. US5 is reduced to the list; FR-011's restore moves out of scope.
- Q: Editing screens in this spec or only API + read-only? → A: Include editing (US2, US3, FR-010), as in the approved mockups.
- Q: Validate em dashes when saving the master? → A: First answered "no" on the canvas; revised after the cto review (B1): **yes, refuse on save**, because the CV rule removes em dashes from all CV text and the agent copies master lines verbatim. The lint stays unchanged (plan R1's lint exemption is dropped).
- Q: Refuse a spaced hyphen or en dash between words on save (OP5)? → A: First yes; revised 2026-12-15: **no check and no error on save** (a recommendation, not a restriction). The lint's spaced-dash check skips exact master strings (otherwise an unrepairable retry loop).
- Q: Open-ended dates (OP6)? → A: Allow `Mon YYYY – Present`.
- Q: Year-only dates (T012 rehearsal; the real master has one `YYYY – Present`)? → A: The month is optional on either side: `YYYY – Present`, `Mon YYYY – Present`, `YYYY – YYYY`, `Mon YYYY – Mon YYYY`, mixed. PO decision 2026-12-15.
- Q: Limit the competencies list? → A: Yes, at most 10 in the master (each CV uses 4 to 6). The current master has 7.
- Q: Several base titles? → A: No, one base title; the agent tailors it per job. Title variants, if wanted, go in the notes for the agent.
- Mockups approved 2026-12-14: see `mockups/README.md`.
