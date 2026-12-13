# evals — 050 gate, loop 1 (`f950103`), 2026-12-07: **FAIL — fix E1–E6, then re-run**

Checked: FR-001–FR-010 and SC-001–SC-006 against `tasks.md`; cto K1–K8 against the plan. K1's evidence (`_jobspy_helpers.py` L53–59 strips JobSpy's Markdown) and the K8 baseline (68 % of `new` jobs from JobSpy) are convincing: after K1, nearly every new job carries `description_md`.

## Blocking

**E1 — Not test-first.** The splitter and fact extractor are implemented in T003 (Foundational) but their tests come later (T009/T010, US5); the sanitizer (T002) is tested in T016 (Polish). Move T009, T010 and T016 before T002/T003 and show them failing first.

**E2 — The precision gate (FR-008, SC-004) has no task.** Needed:
- the conservative flat-text rules, in code, with a fixture of "requirements in a sentence" false positives;
- the gate itself: a config switch (e.g. `flat_split_enabled`, default **off**) that makes jobs without `description_md` show the raw text;
- an operational task: sample 50 flat jobs, show the split to the PO, record precision; switch the flag on only if ≥ 90 %.

**E3 — Missing tests on the data paths.**
- K2: ingest via `POST /v1/ingest/batch` with `description_md` stores it; the direct path too; a payload without it still works.
- K1/T006: for a fixture JobSpy dataframe (LinkedIn and Indeed rows), `description_md` keeps headings and lists, and the flattened `description` is **byte-identical to today's output** (the scorer, cv_agent, dedup and parity read it).
- K3/K6: `GET /v1/me/jobs/{id}` returns typed `sections` and `key_facts` computed on read, from `description_md` else `description`.

**E4 — The vocabulary (FR-009) has no task.** Where it lives (a versioned file, e.g. `config/heading_vocabulary.yml`), how the API loads it (at start-up or with a short cache, so an edit applies without a deploy), and a test that runs the EN/FR/DE fixtures against the file on every change.

**E5 — The goal and coverage (SC-001, SC-002) have no tasks.**
- A small read-only script reporting, per source, the share of `new` jobs with ≥ 2 recognized sections. Set the target from its first run after ingestion ships (the deferred decision).
- An operational task: the PO times 20 recent jobs on the phone (≤ 30 s, ≥ 16/20), recorded in `reviews/`.

**E6 — Release tasks are missing.** Front Vitest for the reading order, open/collapsed defaults and the raw fallback; Lighthouse accessibility on the new job page (light/dark, mobile/desktop); staging with the K4 column step; PO visual check; prod deploy; DoD (nightly, tracker smoke, parity, FELFEL/Lausanne).

## Should fix

- **F1 — A render switch.** A config flag (e.g. `job_sections_enabled`) to fall back to today's job page without a redeploy (Principle XI). Can share the mechanism with E2's flag.
- **F2 — MVP order.** With K3 (compute on read), US3 can ship before the ingestion change: existing jobs show the flat split behind E2's flag. But the real value arrives with K1. Recommend MVP = K1 ingestion + US3 render together.

## Loop 2 (`21950f6`), 2026-12-07: **PASS → `/speckit-implement` may start**
E1 tests T002–T004 before T005/T006 ✅ · E2 T013/T014/T022 ✅ · E3 T010/T012/T015 ✅ · E4 T007 ✅ · E5 T020/T021 ✅ · E6 T023–T025 ✅ · F1 `job_sections_enabled` ✅ · F2 MVP = K1 + US3 ✅.
While implementing: T010, T012 and T015 each carry their own test (write it first); T013's false-positive fixture is written before the rules. Release (T025) goes out with `flat_split_enabled` off; it's switched on only after T022.

## Final gate before release, branch `050-structured-job-sections` @ `1227f31`, 2026-12-13: **PASS once CI is green, then release (T025)**
- Goal path verified through the **API**, not offline: LinkedIn (JobSpy Markdown kept, K1) and Greenhouse (board API + converter) jobs return typed `sections`, `key_facts` and `summary`. Salary and seniority display clean; the `€ 500` false positive is gone.
- Heading coverage: "Other" share of section content 14.4 % → 3.4 % after the vocabulary + keyword fallback + junk filter; 87/91 (95.6 %) of jobs with `description_md` get ≥ 2 sections. Across all `new` jobs on staging it's 11.2 %, because most have no `description_md` yet: the coverage target (SC-002) is measured on prod after a week of imports, not now.
- SC-005 accessibility: 4/4 runs at 100, zero failing audits, after the `link-in-text-block` fix (underlined in-text links). Measured through a local proxy; re-check once on staging after the redeploy.
- 967 pytest, 29 vitest, lint/build green locally; **CI must be green on `1227f31` before the merge.**
- Release (T025) conditions: K4 column step runs before the 049 drift audit; set `job_sections_enabled` **on** in prod explicitly (`staging.sh` only covers staging); `flat_split_enabled` stays **off** (T022 not done); DoD (nightly, tracker smoke, parity, FELFEL/Lausanne).
- Open after release: SC-001 (PO times 20 jobs after a few days of imports), SC-002 target from the first prod coverage run, T022 only if the PO wants old flat jobs split.
- Watch: Indeed returned 401 through JobSpy twice on staging. Indeed is ~45 % of `new` jobs. Check the prod nightly runs' Indeed counts; if they're zero too, that's a separate scraper incident, not 050.

## Coverage after fixes (expected)
FR-001 T002/T006–T008/E3 · FR-002 T003/T009 · FR-003 T009/T010 · FR-004 T003/T010/T013 · FR-005 T012–T014/E6 · FR-006 T003/T009 · FR-007/FR-010 T015 · FR-008 E2 · FR-009 E4 · SC-001/SC-002 E5 · SC-003 T009/T010 · SC-004 E2 · SC-005 T015 · SC-006 T012/E6.
