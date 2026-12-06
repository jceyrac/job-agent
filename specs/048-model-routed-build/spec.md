# Feature Specification: Model-routed build (DeepSeek builds, Claude takes the tasks worth it)

**Feature Branch**: `048-model-routed-build`

**Created**: 2026-12-06

**Status**: Draft, PO decisions folded in (2026-12-06). Ready for `/speckit-plan` (`/speckit-clarify` optional: no open markers).

**Scope**: developer tooling only (`CLAUDE.md`, the `tasks.md` convention, one dev worker command, its log) plus one PATCH amendment of Constitution VII. **No application code, no runtime behaviour change.** Not part of the API roadmap.

**Input**: Jean Claude, 2026-12-06: "I want the vibe-coding part to be a little more clever and work with several models depending on the task, not only DeepSeek. Some building tasks should be handed over to the best model. I want to use my Claude subscription and not pay extra, and use Claude's models only when really efficient so I don't reach my subscription limits too fast. The dev workflow must stay the same: I copy prompts from Claude Desktop to Claude Code."

## Clarifications

### Session 2026-12-06 (PO decisions after the cto review, `reviews/cto.md`)

- **Where the worker lives (was FR-013)** → **B**: tracked in the repo under `scripts/dev/`, with a **PATCH amendment of Constitution VII** scoping "no file other than `core/llm.py` names an LLM provider" to application runtime code (what the guard test `tests/test_guard_llm_provider.py` already enforces). The amendment is run through `/speckit-constitution` as the first task of this spec, before the worker is committed.
- **Claude credit exhausted or rate-limited (was FR-010)** → **A**: stop and ask Jean Claude. No silent re-tag to DeepSeek, no waiting loop, never a paid fallback.
- **Checkpoint commit before each handover** → **yes**: the DeepSeek session makes a local commit on the spec branch before each `[→claude]` task, so the worker starts on a clean tree and the scope check diffs against that commit.
- The cto should-fix items (settings-file check, alias variables, least-privilege permissions, hooks spike, deterministic outcome, time cap) are folded in as FR-014 to FR-018.

## Context

Today every implementation step runs in one Claude Code session pointed at DeepSeek V4 Pro (`claude-deepseek.sh`, untracked). Specs are written in the Claude Desktop Project (Opus, subscription). Hard tasks get no stronger model unless Jean Claude switches sessions by hand.

Constraints that shape the solution (researched 2026-12-06):

- **Subscription only in first-party Claude Code.** Subscription login is meant for "ordinary use of Claude Code and other native Anthropic applications"; third-party harnesses no longer draw on subscription limits since 2026-04-04. A local router forwarding the subscription login is therefore rejected (grey zone, could stop or be billed without warning).
- **Two Claude pools.** Interactive Claude Code and Claude chat share the plan's usage limits (the same limits Jean Claude needs for spec work in Claude Desktop). Since 2026-06-15, non-interactive `claude -p` runs draw from a separate monthly Agent SDK credit; when it is spent and usage credits are off, requests stop and nothing is charged. Anthropic's help page is not fully consistent on this, so SC-003 verifies it on the real account.
- **One endpoint per Claude Code process.** A DeepSeek session cannot spawn a Claude subagent; a Claude task has to run in a separate Claude Code process.

Chosen shape: **DeepSeek stays the main session (unchanged workflow); tasks tagged for Claude are handed to a separate, non-interactive Claude Code run on the subscription.** The alternative (Claude orchestrates, DeepSeek as worker) was rejected because orchestration itself would consume the interactive limits on every task.

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Each task says who builds it (Priority: P1)

When `/speckit-tasks` generates `tasks.md`, every task carries a builder tag: `[→ds]` (DeepSeek, the default) or `[→claude]`. The routing rule lives in `CLAUDE.md`. Jean Claude reads the tags with the task list and can change any of them before `/speckit-implement`.

**Why this priority**: the tag is what makes routing visible and predictable; without it the handover is improvised by a model, which is exactly what costs Claude usage.

**Independent Test**: run `/speckit-tasks` on an existing plan (036b) and check that every task has exactly one tag, that `[→claude]` tasks match the rule, and that a hand-edited tag is respected at implementation.

**Acceptance Scenarios**:

1. **Given** a plan, **When** `/speckit-tasks` runs, **Then** every task line has exactly one builder tag and a task without a qualifying reason is `[→ds]`.
2. **Given** a task that touches a file from the `CLAUDE.md` "NEVER modify" list, a `core/` boundary, the schema, auth or token scopes, LangGraph/async control flow, or test design for a new behaviour, **When** tags are assigned, **Then** it is `[→claude]` with a one-line reason.
3. **Given** Jean Claude changes a tag in `tasks.md`, **When** `/speckit-implement` reaches that task, **Then** the edited tag is the one followed.

---

### User Story 2 — Hand one task to Claude with one command (Priority: P1)

During `/speckit-implement`, the DeepSeek session builds `[→ds]` tasks itself. Before a `[→claude]` task it makes a local checkpoint commit, then runs one command with the task id. Claude builds that task in the same repository, under the same project hooks (lint on edit, tests on stop, CI gate on release commands), then returns a short report. The DeepSeek session reads the report, runs the tests and continues with the next task.

**Why this priority**: this is the capability Jean Claude asked for (the best model builds the tasks that need it) without changing how he works.

**Independent Test**: hand one real `[→claude]` task from 036b to the worker; check that the change is made, the hooks ran, the report is returned, and the Claude usage shows in the non-interactive pool, not in the interactive limits.

**Acceptance Scenarios**:

1. **Given** a `[→claude]` task and a checkpoint commit, **When** the worker runs, **Then** Claude implements only that task, the project hooks run as in an interactive session, and the session receives a report: task id, outcome (`done` / `needs-input` / `failed` / `out-of-scope`), a summary of at most 10 lines, files changed with line counts.
2. **Given** the worker is started from the DeepSeek session, **When** it starts Claude, **Then** none of the DeepSeek session's endpoint, key or model-alias settings reach the Claude run, and Claude authenticates with the subscription login only.
3. **Given** an Anthropic API key is present in the environment, or any Claude Code settings file in scope sets an endpoint or a key, **When** the worker starts, **Then** it refuses to run and says why (no paid or redirected run, ever).
4. **Given** Claude needs a decision it cannot make (ambiguous spec, missing input), **When** it cannot proceed, **Then** it stops with outcome `needs-input` and the question, instead of guessing.

---

### User Story 3 — A Claude task cannot wander (Priority: P1)

Each handed-over task carries its allowed files (the paths `tasks.md` already names for the task). After the run, any file changed since the checkpoint commit and outside that list is reported as `out-of-scope`, and the session stops for Jean Claude's decision.

**Why this priority**: a separate process editing the shared tree is the main new risk; Constitution V (surgical changes) applies to every builder.

**Independent Test**: hand over a task whose prompt invites an extra edit outside its files; the report must flag the file and the session must stop.

**Acceptance Scenarios**:

1. **Given** a task listing `core/cv_agent/lint.py` and `tests/test_cv_agent_lint.py`, **When** Claude also edits `core/cv_agent/nodes.py`, **Then** the outcome is `out-of-scope`, the extra file is named, and nothing proceeds until Jean Claude decides (keep or revert).
2. **Given** uncommitted changes remain after the checkpoint step, **When** the worker starts, **Then** it refuses, so the report's file list only ever contains Claude's changes.

---

### User Story 4 — Jean Claude sees what Claude costs him (Priority: P2)

Every worker run appends one line to a local, untracked log: date, feature, task id, model, duration, outcome. A one-command summary shows, per spec and per month, how many tasks went to each builder. When the Claude credit is exhausted or rate-limited, the worker says so plainly and the session stops for Jean Claude (FR-010).

**Why this priority**: the goal is to protect the subscription limits, which needs measuring, not guessing. Not needed for the first trial run.

**Independent Test**: after three worker runs, the summary lists them with correct counts; a simulated "limit reached" answer produces the clear message and stops the session.

**Acceptance Scenarios**:

1. **Given** worker runs in two specs, **When** Jean Claude asks for the summary, **Then** he sees counts per builder per spec and per month.
2. **Given** the Claude run reports a usage limit, **When** the worker ends, **Then** the outcome is `failed` with reason `claude-limit`, and the session stops and asks Jean Claude what to do.

---

### User Story 5 — Optional cross-model review of a DeepSeek task (Priority: P3)

For a `[→ds]` task Jean Claude flags as risky, the same worker runs Claude in read-only mode on the task's diff against the spec and returns findings, without editing anything.

**Why this priority**: useful but optional; the main gain is building with the right model, not reviewing.

**Independent Test**: run it on one finished `[→ds]` task; it returns findings and the tree is unchanged.

**Acceptance Scenarios**:

1. **Given** a finished `[→ds]` task, **When** review mode runs, **Then** Claude returns findings citing file and line, and no file changes.

### Edge Cases

- **Claude not logged in** on the Mac: the worker stops before any work with "run `claude` and `/login` once".
- **Worker leaves partial changes** (crash, limit or time cap mid-task): outcome `failed`, files listed; nothing is auto-reverted (the checkpoint commit makes a revert one command); the DeepSeek session stops for a decision.
- **Tests red after a Claude task**: the Stop hook blocks once inside the Claude run (if it fires in this mode, see FR-016); the worker's own test run is the backstop; if red, outcome `failed` with the test summary.
- **A `[→claude]` task tries a release command** (`git push … main`, staging, deploy): the existing `ci_gate.py` applies in the Claude run; in addition the worker brief forbids release commands and the permission allow-list does not grant them.
- **Several `[→claude]` tasks in a row**: one at a time, a checkpoint commit before each; no parallel runs in this spec.
- **A task has no file list in `tasks.md`**: the worker refuses it (scope cannot be checked) and asks for the list.
- **The Claude run exceeds the time cap**: it is stopped, outcome `failed` with reason `timeout`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001** `CLAUDE.md` gains a "Builder routing" section: the `[→ds]` / `[→claude]` tags, the default (`[→ds]`), the closed list of reasons for `[→claude]` (US1-2), and the checkpoint-commit rule (FR-005). The list is short on purpose; anything not on it is `[→ds]`.
- **FR-002** In `/speckit-tasks` output, every task line carries exactly one builder tag, and `[→claude]` tasks carry a one-line reason. Implemented through the routing section and the tasks convention, without forking the SpecKit skill files unless the plan shows it is necessary.
- **FR-003** One worker command (tracked under `scripts/dev/`) takes a task id and the feature directory, builds the brief from `tasks.md` plus the spec/plan paths (paths, not pasted content), and runs Claude Code non-interactively in the repository.
- **FR-004** The worker runs Claude with the subscription login only: it clears every endpoint, key and model-alias setting inherited from the DeepSeek session (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_*_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`), and refuses to run when an Anthropic API key is set (US2-2, US2-3).
- **FR-005** Before each `[→claude]` task the DeepSeek session makes a local checkpoint commit on the spec branch (never pushed by the worker). The worker refuses to start if uncommitted changes remain, or when the task has no file list (US3-2, edge case).
- **FR-006** The project hooks in `.claude/settings.json` apply unchanged to the Claude run (verified by FR-016).
- **FR-007** The worker returns a report of at most ~30 lines: task id, outcome (`done` / `needs-input` / `failed` / `out-of-scope`), summary (≤ 10 lines), changed files with line counts, reason when not `done`. The full Claude transcript goes to the untracked log, not into the DeepSeek session (keeps both contexts small).
- **FR-008** Out-of-scope detection: any file changed since the checkpoint commit and not in the task's file list yields `out-of-scope` and stops the session for a PO decision (US3-1).
- **FR-009** The worker brief forbids release commands (push to `main`, staging, merge, deploy), DB writes outside tests, and edits to `.specify/memory/constitution.md`.
- **FR-010** Claude credit exhausted or rate-limited → outcome `failed` with reason `claude-limit`; the session stops and asks Jean Claude. No automatic re-tag, no waiting loop, never a paid fallback.
- **FR-011** Local untracked log under `.claude/logs/`, one line per run (date, feature, task id, model, duration, outcome), plus a summary command (US4).
- **FR-012** Review mode (US5): a read-only Claude run on a task's diff; no file may change.
- **FR-013** Constitution VII is amended (PATCH, via `/speckit-constitution`, first task of this spec) to scope the provider-naming rule to application runtime code; dev tooling under `scripts/dev/` may name providers. `tests/test_guard_llm_provider.py` stays unchanged and green.
- **FR-014** The worker refuses to start if `.claude/settings.json`, `.claude/settings.local.json` or `~/.claude/settings.json` sets an endpoint or key in its `env` block, because a settings-file value overrides the shell and would silently redirect the run. DeepSeek settings live only in the shell (`claude-deepseek.sh`).
- **FR-015** Least privilege: the Claude run gets an explicit permission mode and tool allow-list (read and edit files, `pytest`, `ruff`, `git status` / `git diff`), never a skip-all-permissions mode; release commands are not on the list.
- **FR-016** Hooks in non-interactive mode: a spike, done before the worker is built, records whether each project hook (`lint_edited.py`, `stop_tests.py`, `ci_gate.py`) fires in a non-interactive run. The worker always runs `ruff check .` and `python -m pytest tests/` itself after the Claude run as a backstop.
- **FR-017** The outcome is derived deterministically: changed files and `out-of-scope` from git against the checkpoint commit; `done` / `failed` from exit codes and the worker's own test run; only `needs-input` comes from Claude, through a fixed marker line. Claude's prose never decides the outcome.
- **FR-018** Time cap: each Claude run has a wall-clock limit that fits the calling session's command timeout (the DeepSeek session's shell tool stops a foreground command after at most 10 minutes), or runs detached with a status file the session polls; the plan picks one. A run past the cap is stopped with reason `timeout`.

### Key Entities

- **Builder tag**: per task in `tasks.md`; `[→ds]` or `[→claude]`, plus a one-line reason for the latter.
- **Checkpoint commit**: local commit made before each handover; the baseline for the scope check and a one-step revert.
- **Worker brief**: what the Claude run receives: task id and text, allowed files, paths to spec/plan/constitution, forbidden actions, report format.
- **Worker report**: what the DeepSeek session receives back (FR-007).
- **Run log line**: one per worker run (FR-011).

## Non-goals

- No change to application code, `core/llm.py`, the pipeline's LLM provider, the API, the tracker or `web/`.
- No router or proxy; no OpenRouter; no Anthropic API key; no subscription login outside first-party Claude Code.
- No Claude subagent inside the DeepSeek session (not possible with one endpoint per process).
- No parallel builders and no git worktrees in this spec (possible follow-up once the sequential flow is proven).
- No routing decided by a model at implementation time; the tag decides, and Jean Claude can edit it.
- No change to how specs are written in Claude Desktop.
- No change to `tests/test_guard_llm_provider.py`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** Zero Anthropic charges outside the subscription over the first two weeks of use (billing page checked).
- **SC-002** A handover is one command, and the report reaches the DeepSeek session in at most ~30 lines.
- **SC-003** After the first Claude task, its usage appears in the non-interactive (Agent SDK) pool and the interactive limits are unchanged by it (usage page checked once; if not, the spec is revisited before wider use).
- **SC-004** On the 036b trial, at most about one task in four is tagged `[→claude]` [PROPOSED — PO to confirm the target], and every `[→claude]` task cites a reason from the FR-001 list.
- **SC-005** No out-of-scope change from a Claude run reaches a pushed commit without Jean Claude's explicit decision (trial plus first two weeks).
- **SC-006** `ruff check .` and `python -m pytest tests/` stay green; the existing guard tests (incl. `test_guard_llm_provider.py`) pass unchanged.
- **SC-007** The worker refuses to start in each seeded misconfiguration: API key set, endpoint in a settings file, uncommitted changes, task without file list.

## Assumptions

- Claude Code on Jean Claude's Mac is logged in to his subscription once (`/login`); the DeepSeek key stays in the untracked `.env` used by `claude-deepseek.sh`.
- The Claude run uses the subscription's default strong coding model; an optional `[→claude:opus]` tag is a possible follow-up, not in this spec.
- Trial: two or three `[→claude]` tasks from 036b, run sequentially.
- The worker is dev tooling on the Mac only; it never runs on verva or in CI.
