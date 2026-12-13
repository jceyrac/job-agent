# Tasks: Subscription-first build with a budget guardrail, DeepSeek as fallback

**Input**: `specs/048-model-routed-build/` — `plan.md` (phases A–G, cto plan review applied), `spec.md`, `reviews/cto.md`
**Tests**: requested (plan Phase D, SC-005, constitution Development Workflow step 3). Test tasks come first; a test that is red by design is **committed together with the task that makes it green** (FR-008), never alone.
**Commit rule for every task below**: tick the task here; commit at every green point = `ruff check .` and `python -m pytest tests/` both green. Marker `[commit]` = a green point, commit here with a descriptive message.

## Format: `- [ ] [ID] [P?] [Story?] Description with file path`

- **[P]**: parallelizable (different files, no dependency on an incomplete task)
- **[USn]**: user story from `spec.md` (US1 status line, US2 guardrail hook, US3 lossless switch, US4 measurement)

## Paths (from plan.md)

`.claude/hooks/builder_common.py`, `.claude/hooks/statusline.py`, `.claude/hooks/budget_guard.py`, `.claude/settings.json`, `.claude/budget.json` (untracked), `.claude/logs/usage_snapshot.json` and `.claude/logs/builder_usage.jsonl` (untracked), `scripts/dev/__init__.py`, `scripts/dev/usage_summary.py`, `tests/test_builder_guard.py`, `CLAUDE.md`, `.specify/memory/constitution.md`.

---

## Phase 0: Pre-implementation gate

- [ ] T000 Evals gate before implementation (light, tooling spec; plan Phase G, protocol §6). The review runs in the Claude Desktop Project on `spec.md` + `plan.md` + `tasks.md`; this task is **wait for `specs/048-model-routed-build/reviews/evals.md` to exist with verdict PASS**. Do not start T001 on a missing file or any other verdict; report the findings to Jean Claude instead. (T000 keeps its number so T001–T027 references stay stable.)

---

## Phase 1: Setup

- [X] T001 Move the 048 work to its own branch, with an explicit checklist (cto plan review, should-fix). Current branch is `050-structured-job-sections` with uncommitted edits from both specs.
  1. Run `git status --short` and **show the output to Jean Claude** before any commit.
  2. **Branch from `main`, not from 050** (evals blocking finding: the spec's Release line merges 048 onto `main` ff-only with no staging or deploy, so any unmerged 050 commit would ship unreviewed). Carry only the 048 files:
     `git stash push -u -- .specify/feature.json specs/048-model-routed-build CLAUDE.md` (`-u` is needed: `plan.md` and `tasks.md` are untracked) → `git switch -c 048-model-routed-build main` → `git stash pop`.
     On a `CLAUDE.md` conflict, re-apply the plan-pointer line by hand (`specs/048-model-routed-build/plan.md` between the SPECKIT markers) and show `git diff CLAUDE.md`. `web/src/styles/app.css` is not in the stash and stays on 050; if `git switch` refuses because of it, stash it separately (`git stash push -- web/src/styles/app.css`, show `git stash list`) and pop it back only once on 050.
  3. Run `git diff CLAUDE.md` and **show it**: it must contain the plan-pointer line only (if anything else differs, stop and ask). Then stage **exactly**: `CLAUDE.md` (the plan pointer line only), `.specify/feature.json`, `specs/048-model-routed-build/` (spec.md, plan.md, tasks.md, checklists/, reviews/). Use explicit paths, never `git add -A` or `.`.
  4. `web/src/styles/app.css` is **not** staged and belongs to 050 and is never committed on 048 (it stays in the working tree or, per step 2, in a separate stash); verify with `git diff --cached --stat` that it is absent and show that output.
  5. Commit (docs only, no Python touched): `docs(048): spec, plan, tasks and cto reviews for the builder guardrail`.
  **As executed (2026-12-13)**: step 1 status shown; `git log --oneline -- specs/048-model-routed-build` on 050 showed only `210d425` (a 047 commit that had swept the 2026-12-06 draft of spec.md, reviews/cto.md and checklists/requirements.md into history), and `main` already held those three files, identical to 050 `HEAD` (`CLAUDE.md` and `.specify/feature.json` also identical). Because the stash base equals `main`, the stash/pop of step 2 applied cleanly, so the copy-to-`/tmp` variant was not needed and nothing was left in `/tmp`. `git stash push -u -m 048-carry -- .specify/feature.json CLAUDE.md specs/048-model-routed-build` → `git switch -c 048-model-routed-build main` → `git stash pop` (no conflict, stash dropped by the pop). `git diff CLAUDE.md` showed the plan-pointer line only. `web/src/styles/app.css` was no longer modified on 050 (nothing to keep out). `reviews/evals.md` is part of this first commit.
  6. If 050 work resumes before 048 is merged: on 050, restore the pointer (`specs/050-structured-job-sections/plan.md` between the SPECKIT markers in `CLAUDE.md`) and `.specify/feature.json` to `{"feature_directory":"specs/050-structured-job-sections"}`. Do not do it on 048. [commit]
- [X] T002 Constitution VII PATCH via `/speckit-constitution` (FR-011, plan Phase A). **Scoping only; no network clause** (cto plan review, blocking: `ci_gate.py` calls `gh`). Instruction to give the skill: PATCH 2.1.2 → 2.1.3, Principle VII only; "Aucun autre fichier ne nomme un fournisseur LLM." becomes: no file of the application runtime code other than `core/llm.py` names an LLM provider; developer tooling under `.claude/` and `scripts/dev/` MAY name providers and their variables and MUST NOT output or log secret values. Update the Sync Impact Report (version line, PATCH rationale, modified section VII; no principle changes meaning). Check `.specify/templates/` stay in sync (none expected to change). In `/Users/jeanclaudevd/AI-Suite/job_agent/CLAUDE.md` align the "No file other than `core/llm.py` names an LLM provider" bullet with the same scoping and change "constitution … v2.1.1" to v2.1.3. Gate: `python -m pytest tests/test_guard_llm_provider.py` unchanged and green; `ruff check .` green. Files: `.specify/memory/constitution.md`, `CLAUDE.md`. [commit]

**Checkpoint**: branch exists, constitution amended, suite green.

---

## Phase 2: Foundational — spike (go/no-go) and shared helper

**Nothing in Phase 3+ starts before T006 records a go.**

- [X] T003 Spike 1, status-line input (plan Phase B). On Claude Code 2.1.346, in a VS Code terminal with plain `claude` logged in to the subscription, temporarily point a `statusLine` command, as a temporary entry in `.claude/settings.local.json` (untracked; removed afterwards), at a throwaway script (kept outside the repo, e.g. in the scratchpad) that writes its stdin JSON to a file in **`/tmp`** (outside the repo; cto should-fix). Send one prompt, then record from the dump: presence of `rate_limits.five_hour.used_percentage`, `rate_limits.seven_day.used_percentage`, both `resets_at`; units (percent 0–100 vs fraction; epoch seconds vs ISO); whether present before the first response; refresh cadence; presence of `model.id` and `session_id`; any extra-usage / spend-limit window. Repeat once in a `./claude-deepseek.sh` session and record what is present or absent. Do not keep or paste raw values anywhere. Remove the temporary `statusLine` entry from `.claude/settings.local.json` afterwards.
- [X] T004 Spike 2, prompt refusal (plan Phase B), same throwaway approach. Register a `UserPromptSubmit` hook as a temporary entry in `.claude/settings.local.json` (untracked; not committed) and test: (a) exit code 2 with a stderr message; (b) exit 0 with JSON `{"decision":"block","reason":"…"}`. Record for each: prompt refused or not, message visible to the user in the terminal, typed prompt kept or erased, turn not started. Also test a non-blocking user-visible warning on an allowed prompt (candidate: exit 0 with JSON `systemMessage`) versus plain stdout (injected as model context, not shown). Remove the temporary hook entry from `.claude/settings.local.json` afterwards.
- [X] T005 Spike 3 and 4, environment and precedence (plan Phase B). In the status-line and hook throwaways record only booleans/names, never values: are `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL` visible to the hook and status line in the `./claude-deepseek.sh` session; is a settings-file `env` block visible the same way; is `CLAUDE_PROJECT_DIR` set for the status line as for hooks; does a project `statusLine` override a user-level one.
- [X] T006 Write `specs/048-model-routed-build/research.md` and clean up. Content: **field names, units and presence only, never raw values**; the refusal mechanism that works (exit 2 vs JSON block) and how a fail-open warning is shown to the user; environment findings; the go/no-go verdict against the plan's criteria (rate_limits present AND a prompt can be refused visibly) with the fallback applied if not (plan Phase B: absent `rate_limits` → stop and report to Jean Claude; hook mechanism mismatch → use the one that works; no visible warning on allow → status-line-only `GUARDRAIL OFF: <reason>`). Then **delete the `/tmp` dump files** and the throwaway scripts, and confirm with `ls` that nothing remains (note the confirmation in `research.md`). If the verdict is no-go, **stop and report; do not continue to T007.** [commit]
- [X] T007 Write the failing tests for the shared helper in `tests/test_builder_guard.py` (load `.claude/hooks/builder_common.py` via `importlib` exactly like `tests/test_dev_hooks.py`; inject `now`; no subprocess, no network). Include the **detection precedence table test** for `detect_builder(env, model_id)` (cto should-fix) with at least these rows:
  | env | model id | expected |
  |---|---|---|
  | `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`, `ANTHROPIC_AUTH_TOKEN` set | `deepseek-v4-pro` | `DEEPSEEK` |
  | same deepseek host + token | `None` | `DEEPSEEK` |
  | deepseek host, no token | `deepseek-v4-pro` | `DEEPSEEK` |
  | no `ANTHROPIC_BASE_URL`, nothing else | `claude-sonnet-5-5` | `SUBSCRIPTION` |
  | `ANTHROPIC_BASE_URL=https://api.anthropic.com` only | `claude-sonnet-5-5` | `SUBSCRIPTION` |
  | no custom endpoint, `ANTHROPIC_API_KEY` set | `claude-sonnet-5-5` | `UNKNOWN` (reason: API billing) |
  | no custom endpoint, `ANTHROPIC_AUTH_TOKEN` set | `claude-sonnet-5-5` | `UNKNOWN` (reason: gateway token) |
  | foreign host (`https://gateway.example.com`) | `claude-sonnet-5-5` | `UNKNOWN` |
  | deepseek host but model id starts with `claude` | `claude-sonnet-5-5` | `UNKNOWN` (signals disagree) |
  | no custom endpoint but model id contains `deepseek` | `deepseek-v4-pro` | `UNKNOWN` (signals disagree) |
  | environment unreadable (`env=None`) and no model id | `None` | `UNKNOWN` |
  | clean env, no model id (the hook's real view: its input has no model id, per `research.md`) | `None` | `SUBSCRIPTION` |
  | unrecognised model family | `mystery-model-1` | `UNKNOWN` |
  Also tests for: `load_config` (defaults when file absent, partial, corrupt, non-numeric → defaults + warning flag), `load_snapshot` (missing/unreadable/stale), `decide` rows below (written now, red until T009), and an output/log secret test (seed `ANTHROPIC_AUTH_TOKEN=secret-xyz` and `ANTHROPIC_API_KEY=secret-abc`; assert neither string appears in any returned message, snapshot or log line). Rows for `decide` (all with injected `now`):
  weekly == threshold → refuse; weekly just below → allow; 5-hour ≥ 85 → refuse with reset time in the message; window `resets_at` in the past → ignored → allow; window absent → ignored; snapshot missing/unreadable/older than freshness → warn (allow); `DEEPSEEK` → allow, empty message; `UNKNOWN` → warn (allow); raised threshold in config → allow; refusal message contains figures, thresholds, reset time, the `.claude/budget.json` path and the continuation line (T016 text); corrupt config → defaults + warn.
  Do not commit this test file alone: it is red by design until T008–T009. **Same-turn rule (analyze W1)**: do this test task and its implementation task in the same turn where possible; if a turn ends in between, one Stop-hook block on the red suite is expected and acceptable. Never weaken or bypass the hook. [no commit]
- [X] T008 Implement `detect_builder`, `load_config`, `load_snapshot`, `write_snapshot` (atomic: temp file + `os.replace`, mode 0600), `append_log` (JSONL, `.claude/logs/`, no secrets, creates the directory) and `ensure_config` (creates `.claude/budget.json` with defaults weekly 60, 5-hour 85, freshness 30 min, **mode 0600**, and appends **one log line** `{"event":"config_created","path":…}` when it creates the file; no log line if it already exists) in `/Users/jeanclaudevd/AI-Suite/job_agent/.claude/hooks/builder_common.py`. Pure stdlib. Precedence exactly as in `plan.md` "Session detection": deepseek host → `DEEPSEEK`; other custom host → `UNKNOWN`; no custom endpoint + `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` → `UNKNOWN`; else subscription-side; then combine with the model-id signal (agree → label, one available → that label, disagree or none → `UNKNOWN`). Paths resolve from `CLAUDE_PROJECT_DIR`, falling back to the repo root of the script. Make the detection, config, snapshot and log tests from T007 pass (the `decide` tests may still be red until T009; if so, do not commit yet).
- [X] T009 Implement `decide(snapshot, config, builder, now) -> Decision(action, message, figures)` and the message formatters in `.claude/hooks/builder_common.py` per `plan.md` "Decision logic" (allow / warn / refuse; reset-passed window ignored; missing or stale snapshot → warn; `DEEPSEEK` → allow silently; `UNKNOWN` → warn; config errors → defaults + warn; never raises; one-clause note that a long turn can overshoot). The continuation line constant is defined once here (text in T016). Run `ruff check .` and `python -m pytest tests/`: **all green**, including `tests/test_dev_hooks.py` and `tests/test_guard_llm_provider.py` untouched. Commit T007–T009 together. [commit]

**Checkpoint**: go verdict recorded, shared logic green and covered; no user-visible change yet (nothing is wired in `settings.json`).

---

## Phase 3: User Story 1 — See the builder and the budget (Priority: P1) 🎯 MVP

**Goal**: both terminals show `SUBSCRIPTION` or `DEEPSEEK`; the subscription one shows 5-hour and weekly usage, resets and thresholds; missing figures show `usage: unknown — check /usage`.
**Independent test**: open both sessions; labels are right; after one exchange the subscription session shows both percentages and resets.

- [X] T010 [US1] Add failing status-line tests to `tests/test_builder_guard.py` (drive `statusline.run(payload, env, now)`; fixtures built from the field shapes recorded in `research.md`): US1-1 subscription line with both windows, resets and thresholds; US1-2 `DEEPSEEK` line with model and no percentages and **no snapshot written**; US1-3 missing figures → `usage: unknown — check /usage`; one window absent → renders the other; `UNKNOWN` builder → red `BUILDER UNKNOWN` with reason and host only (never a credential); `PAID OVERFLOW ON` only if T006 found a spend-limit field, otherwise skip with a comment citing `research.md`; any exception → `statusline error: <type>`, exit 0; snapshot written atomically with mode 0600 in subscription mode; first-seen `session_id` appends one `session_start` log line (also for `DEEPSEEK`, without figures), the same `session_id` twice appends once; first run creates `budget.json` (mode 0600) and one `config_created` log line (covers `ensure_config`). Red by design until T011. **Same-turn rule (analyze W1)**: do this test task and its implementation task in the same turn where possible; if a turn ends in between, one Stop-hook block on the red suite is expected and acceptable. Never weaken or bypass the hook. [no commit]
- [X] T011 [US1] Implement `/Users/jeanclaudevd/AI-Suite/job_agent/.claude/hooks/statusline.py` (imports `builder_common`; reads stdin JSON; prints one line; writes the snapshot in subscription mode only; calls `ensure_config`; logs `session_start` once per new `session_id`; catches everything and exits 0). Output format per `plan.md` Phase C. No "budget left" number: the cto nice-to-have is **declined** (the two percentages with their thresholds already show it). If T006 found no `session_id`, log session start from a `SessionStart` hook entry instead and note it in `research.md`. Make T010 green.
- [X] T012 [US1] Add the `statusLine` entry to `/Users/jeanclaudevd/AI-Suite/job_agent/.claude/settings.json` (using the command form T005 validated for the status line (the `"$CLAUDE_PROJECT_DIR"/.venv/bin/python …` pattern of the existing hooks if `CLAUDE_PROJECT_DIR` is set there, otherwise the form `research.md` records); keep the existing `Stop`, `PostToolUse`, `PreToolUse` entries byte-for-byte). Run `ruff check .` and `python -m pytest tests/`: green. Commit T010–T012. [commit]
- [ ] T013 [US1] Manual check in VS Code: open `claude` and `./claude-deepseek.sh`, confirm the three US1 acceptance scenarios on screen, confirm `.claude/budget.json` and `.claude/logs/` exist, are untracked (`git status` clean for them) and the files are mode 0600. Record the result in `research.md` (fields and outcomes only).

**Checkpoint**: US1 delivers value alone (visible builder and budget, no blocking yet).

---

## Phase 4: User Story 2 — The subscription session stops at the budget (Priority: P1)

**Goal**: at weekly ≥ 60% or 5-hour ≥ 85% the next prompt is refused with figures, reset and switch instructions; fails open with a visible warning; does nothing in DeepSeek.
**Independent test**: set the threshold just below current usage → refusal; raise it → accepted.

- [ ] T014 [US2] Add failing hook tests to `tests/test_builder_guard.py` (drive `budget_guard.run(payload, env, now)` with seeded snapshots and configs): US2-1 weekly refusal with all message parts; US2-2 5-hour refusal naming the reset; US2-3 passed `resets_at` ignored; US2-4 missing/stale snapshot → accepted with the warning surfaced by the mechanism recorded in `research.md`; US2-5 `DEEPSEEK` → exit 0, no output, **no log line**; US2-6 raising the threshold in `budget.json` → next call accepted; `UNKNOWN` → accepted + warning; an unexpected exception inside the hook → exit 0 with a warning; refusal appends exactly one `guardrail_stop` log line (builder, both percentages, `session_id`, no secret); exit codes follow `specs/044b-dev-quality-gates/contracts/hooks.md` (0 pass, 2 blocking, other non-zero non-blocking). Red by design until T015. **Same-turn rule (analyze W1)**: do this test task and its implementation task in the same turn where possible; if a turn ends in between, one Stop-hook block on the red suite is expected and acceptable. Never weaken or bypass the hook. [no commit]
- [ ] T015 [US2] Implement `/Users/jeanclaudevd/AI-Suite/job_agent/.claude/hooks/budget_guard.py` using the refusal and warning mechanisms validated in `research.md` (T006), delegating all decisions to `builder_common.decide`. Make T014 green.
- [ ] T016 [US2] Add the `UserPromptSubmit` entry (timeout 5 s, same command pattern) to `.claude/settings.json`. Define the continuation-line text in `builder_common.py` (single constant, used by the refusal message and quoted verbatim in T018): `./claude-deepseek.sh` then paste: "Continue /speckit-implement for the current spec at the first unticked task in tasks.md. First run git status and report uncommitted changes; ask me whether to keep or discard them before doing anything else." Confirm `ci_gate.py`, `lint_edited.py` and `stop_tests.py` are unmodified (`git diff --stat` shows none). Run `ruff check .` and `python -m pytest tests/`: green. Commit T014–T016. [commit]
- [ ] T017 [US2] Manual SC-005 run on the real setup: set `weekly` in `.claude/budget.json` just below the current weekly figure → next prompt refused with the message visible; set it back above → accepted; confirm in the `./claude-deepseek.sh` terminal that nothing happens. Record outcomes in `research.md`.

**Checkpoint**: US1 + US2 working; rollback = remove the `statusLine` and `UserPromptSubmit` entries.

---

## Phase 5: User Story 3 — Switching to DeepSeek loses nothing (Priority: P1)

**Goal**: ticked tasks, commits at green points, one pasted line to resume, uncommitted-change check on resume.
**Independent test**: build two tasks in the subscription session, force the stop, continue in DeepSeek; it resumes at task three and asks about uncommitted changes first.

- [ ] T018 [US3] Add the "Builder sessions" section to `/Users/jeanclaudevd/AI-Suite/job_agent/CLAUDE.md` after "Infrastructure" (FR-007, FR-008, FR-009): the two terminals (`claude`, `./claude-deepseek.sh`); Sonnet default in the subscription session, Opus only on Jean Claude's request; the commit rule (tick every finished task in `tasks.md`; commit locally at every green point = `ruff check .` + `python -m pytest tests/` green; a red-by-design task is committed with the task that makes it green; pushing and the CI gate unchanged); the continuation line quoted verbatim from T016; the resume check (report uncommitted changes, ask keep or discard, before anything else); "never source `claude-deepseek.sh` or `.env` in the subscription terminal; never put an endpoint or key in a Claude Code settings file"; the location of `.claude/budget.json` and that raising a threshold there is the only override; the one-turn overshoot note. Keep it short and do not touch other sections. A test in `tests/test_builder_guard.py` asserts the continuation line in `CLAUDE.md` equals the constant in `builder_common.py` (so they cannot drift). Run `ruff check .` and `python -m pytest tests/`: green. [commit]
- [ ] T019 [US3] Manual SC-004 run (acceptance US3-1 to US3-4): in the subscription session build two real tasks of a small spec, confirm each is ticked and committed at its green point and that a red-by-design task is ticked but committed with its fix; force the stop with a low threshold; in the DeepSeek session paste the continuation line; confirm it reports uncommitted changes first, resumes at the first unticked task, repeats nothing, and the switch took under two minutes. Record the result in `research.md`.

**Checkpoint**: US3 verified end to end.

---

## Phase 6: User Story 4 — Measure what it saves (Priority: P2)

**Goal**: weekly per-builder session counts and guardrail stops from the local log.
**Independent test**: after a week of use, the summary shows correct counts.

- [ ] T020 [P] [US4] Add failing summary tests to `tests/test_builder_guard.py` over a seeded JSONL: ISO-week bucketing; counts of `session_start` per builder; `guardrail_stop` count; peak weekly percentage; empty or absent log → a clear "no data" line, exit 0; malformed line skipped without failing; `config_created` events ignored; output ends with the reminder to note DeepSeek spend by hand from the console (SC-001 baseline: week of 2026-12-01). Red by design until T021. **Same-turn rule (analyze W1)**: do this test task and its implementation task in the same turn where possible; if a turn ends in between, one Stop-hook block on the red suite is expected and acceptable. Never weaken or bypass the hook. [no commit]
- [ ] T021 [US4] Create `/Users/jeanclaudevd/AI-Suite/job_agent/scripts/dev/__init__.py` (empty) and `/Users/jeanclaudevd/AI-Suite/job_agent/scripts/dev/usage_summary.py`, run as `python -m scripts.dev.usage_summary [--weeks N]` (module launch rule); stdlib only, reads `.claude/logs/builder_usage.jsonl`. It loads the path helper from `.claude/hooks/builder_common.py` **by file path with `importlib.util.spec_from_file_location`**, exactly as `tests/test_dev_hooks.py` does (`.claude/hooks/` is not an importable package; no `sys.path` edits, no duplicated helper). Make T020 green; `ruff check .` and `python -m pytest tests/` green. Commit T020–T021. [commit]
- [ ] T022 [US4] Add the one-line usage of `python -m scripts.dev.usage_summary` to the "Builder sessions" section of `CLAUDE.md` and to the "Commands" block (one line, no other change). [commit]

---

## Phase 7: Polish and gates

- [ ] T023 Confirm the guards unchanged and green: `git diff main -- tests/test_guard_llm_provider.py tests/test_dev_hooks.py .claude/hooks/ci_gate.py .claude/hooks/lint_edited.py .claude/hooks/stop_tests.py` is empty; `ruff check .` and `python -m pytest tests/` green; `git check-ignore -v .claude/budget.json .claude/logs/usage_snapshot.json .claude/logs/builder_usage.jsonl` shows all three ignored; `git ls-files .claude` lists only `settings.json` and `hooks/`.
- [ ] T024 No-secret and no-network audit for FR-012 (status line and budget hook only): grep `builder_common.py`, `statusline.py`, `budget_guard.py` for `socket`, `urllib`, `requests`, `subprocess`, `http` (expected: none) and confirm the secret-leak test from T007 covers stdout, stderr, snapshot and log.
- [ ] T025 Post-implementation evals run (light, tooling spec; the pre-implementation gate is T000): in the Claude Desktop Project, have the `evals` review the result against the acceptance criteria and the definition of done; **wait for the updated `specs/048-model-routed-build/reviews/evals.md` to carry verdict PASS** before T026.
- [ ] T026 Release per the spec's **Release** line (reduced process, nothing runs on verva): CI green on the exact SHA (the `ci_gate.py` hook enforces it), then before the merge run `git log --oneline main..HEAD` and **show it**: it must list only 048 commits (stop and ask if any 050 or other commit appears); then `git merge --ff-only <full-sha>` onto `main` (refuse non-ff), **only after Jean Claude's explicit approval**. No staging, no deploy.
- [ ] T027 After rollout, follow-ups on the calendar, not code: week-one review of `python -m scripts.dev.usage_summary` to tune the thresholds (FR-006); at two weeks check SC-001 (DeepSeek console vs the week of 2026-12-01 baseline, target at most half) and SC-002 (Anthropic billing page: zero charges outside the subscription). Record in `specs/048-model-routed-build/reviews/` or the spec Clarifications.

---

## Dependencies and order

- Phase 0 (T000, evals gate PASS) before everything; then Phase 1 (T001 → T002); T002 touches `CLAUDE.md`, T001 commits it first.
- Phase 2: T003, T004, T005 are independent experiments but share one terminal setup, so run them in one sitting; T006 needs all three. T007 → T008 → T009 are sequential (same files); T007 may be drafted while the spike runs, but T008–T009 start only after T006 records a go.
- US1 (T010–T013) needs Phase 2. US2 (T014–T017) needs Phase 2 and the spike mechanism; it can follow US1 immediately or run before it (independent files), but both edit `.claude/settings.json` and `tests/test_builder_guard.py`, so do not run them in parallel.
- US3 (T018–T019) needs the continuation-line constant (T016) and benefits from US1+US2 for the manual run.
- US4 (T020–T022): T020 is marked [P] only against documentation work; the log writer already exists (T008, T011, T015), so it can start after Phase 2, but it edits the shared test file.
- Phase 7 last.

## Parallel opportunities

Few, by design (one shared test file, one shared settings file): T020 can be drafted while T018 is written (different files); the spike experiments T003–T005 can share one session; T023 and T024 are independent read-only checks.

## Implementation strategy

- **MVP = Phase 1 + Phase 2 + US1** (visible builder and budget, no blocking): usable the same day, reversible by removing one settings entry.
- Then **US2** (the guardrail), **US3** (documented commit rule and verified switch), **US4** (measurement).
- After every `[commit]` the suite is green; after the spike a no-go stops the whole spec and goes back to Jean Claude (nothing past T006 is built on an unverified assumption).

## Requirement coverage

FR-001 T011 · FR-002 T008, T011 · FR-003 T009, T015 · FR-004 T009, T015 · FR-005 T008, T011, T015 · FR-006 T008, T016, T017 · FR-007 T018 · FR-008 T018, T019 (and the `[commit]` markers above) · FR-009 T016, T018, T019 · FR-010 T008, T011, T015, T021 · FR-011 T002 · FR-012 T008–T015, T024. SC-001/SC-002 T027 · SC-003 T009, T014 · SC-004 T019 · SC-005 T014, T017 · SC-006 T009, T023.
