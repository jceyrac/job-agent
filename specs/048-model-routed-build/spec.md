# Feature Specification: Subscription-first build with a budget guardrail, DeepSeek as fallback

**Feature Branch**: `048-model-routed-build`

**Created**: 2026-12-06 · **Rewritten**: 2026-12-13 (shape changed, see Clarifications)

**Status**: Plan and tasks done; analyze findings I2, I3, U2 folded in (2026-12-13). Pre-implementation evals gate PASS (`reviews/evals.md`). Ready for `/speckit-implement`.

**Scope**: developer tooling only: a status line, one hook, a `CLAUDE.md` section, a local usage log, plus the PATCH amendment of Constitution VII already decided. **No application code, no runtime behaviour change.** Not part of the API roadmap.

**Release**: nothing runs on verva, so the release process is reduced to: CI green on the exact SHA, then `git merge --ff-only` onto `main`, approved by Jean Claude. No staging, no deploy (the CI gate hook still applies to the merge and push).

**Input**: Jean Claude, 2026-12-06 and 2026-12-08: "I want the vibe-coding part to be more clever and use several models, not only DeepSeek. I want to use my Claude subscription and not pay extra. […] I'd like to use Claude Code with Anthropic models up to a limited amount of subscription consumption, then switch to Claude Code with DeepSeek when that limit is reached. Both in VS Code."

## Clarifications

### Session 2026-12-13 — shape changed

- The first draft (per-task handover from a DeepSeek session to a non-interactive Claude run) would have saved only a small share of DeepSeek tokens: the DeepSeek main session keeps carrying the conversation, and the Claude runs draw on the small monthly Agent SDK credit, not on the interactive limits Jean Claude leaves unused. **New P1: whole build sessions run on the subscription first, under a budget guardrail, and switch to DeepSeek when the budget is reached.** The per-task handover is deferred to a follow-up spec (Non-goals).
- Both sessions run in VS Code's integrated terminal: `claude` (subscription) and `./claude-deepseek.sh` (DeepSeek). The terminal is required because the guardrail reads the status line, which is a terminal feature.
- **PO decisions after the cto review (`reviews/cto.md`)**: (1) commit rule = tick every task, commit at every green point (FR-008); (2) thresholds = 60% weekly, 85% 5-hour, tuned after week one (FR-006); (3) SC-001 target = DeepSeek spend at most half of the baseline week. Jean Claude confirmed usage credits are off on his account.

### Session 2026-12-06 — decisions kept

- **Constitution VII PATCH (decision B)**: scope "no file other than `core/llm.py` names an LLM provider" to application runtime code, via `/speckit-constitution`, first task of this spec. Still needed: the status line and hook must read endpoint and key variables whose names contain a provider name, and they are tracked under `.claude/`.
- **Never a paid fallback** (decision A in spirit): when Claude is unavailable or over budget, the session stops and Jean Claude switches; nothing is billed beyond the subscription.
- **Commit discipline** (former checkpoint-commit decision, refined 2026-12-13 to respect the green-suite rule): every finished task is ticked in `tasks.md`; work is committed locally at every green point, so a switch between sessions never loses work.

## Context

- Claude Code on the subscription and Claude chat (Claude Desktop, where Jean Claude writes specs and reviews with Opus) **share one pool**: a 5-hour session limit and a weekly limit. A coding budget must leave room for the spec work.
- Claude Code passes the plan usage to the status-line command on every refresh: `rate_limits.five_hour.used_percentage` and `rate_limits.seven_day.used_percentage`, each with `resets_at`. They are present for Pro/Max subscribers only after the first response of a session, and either window may be absent. A known bug report says the object was missing in one version, so the guardrail must degrade gracefully.
- DeepSeek sessions (`claude-deepseek.sh`) are billed by DeepSeek per token; most of the cost is the conversation context resent every turn. Moving whole sessions to the subscription removes that cost for those sessions.
- The project hooks in `.claude/settings.json` apply to **both** sessions, so anything added there must behave correctly in the DeepSeek session too (do nothing there).

## User Scenarios & Testing *(mandatory)*

### User Story 1 — Always see which builder and how much budget is left (Priority: P1)

In both VS Code terminals, the Claude Code status line shows which builder the session uses (`SUBSCRIPTION` or `DEEPSEEK`) and, for the subscription session, the 5-hour and weekly usage in percent, with the time until each resets and the configured budget.

**Why this priority**: it removes the main risk of the two-session setup (coding in the wrong session without noticing) and makes the budget visible before any blocking exists.

**Independent Test**: open both sessions; each shows the right builder label; after one exchange the subscription session shows both percentages and their resets.

**Acceptance Scenarios**:

1. **Given** a session started with plain `claude`, **When** the first response arrives, **Then** the status line shows `SUBSCRIPTION`, the 5-hour and weekly percentages, their reset times, and the budget threshold.
2. **Given** a session started with `./claude-deepseek.sh`, **When** it runs, **Then** the status line shows `DEEPSEEK` and no subscription percentages.
3. **Given** the usage figures are missing (before the first response, or absent from the status-line input), **When** the status line refreshes, **Then** it shows `usage: unknown — check /usage` instead of numbers.

---

### User Story 2 — The subscription session stops at the budget (Priority: P1)

When the weekly usage reaches the budget threshold (default 60%) or the 5-hour usage reaches its threshold (default 85%), the next prompt in the subscription session is refused with a clear message: finish or commit, then continue in the DeepSeek terminal. The turn already running is never interrupted.

**Why this priority**: this is the guardrail Jean Claude asked for: use the subscription first, but never at the expense of his spec work in Claude Desktop, and never into paid overflow.

**Independent Test**: set the threshold just below the current weekly usage; the next prompt is refused with the message; set it back above and prompts are accepted again.

**Acceptance Scenarios**:

1. **Given** the latest recorded weekly usage is at or above the weekly threshold, **When** Jean Claude submits a prompt in the subscription session, **Then** the prompt is refused with: the usage, the threshold, the reset time, and the switch instructions (US3).
2. **Given** the 5-hour usage is at or above its threshold, **When** a prompt is submitted, **Then** it is refused the same way, and the message says the window resets at the given time.
3. **Given** a window's `resets_at` is in the past, **When** a prompt is submitted, **Then** that window's old figure is ignored (the limit has reset).
4. **Given** the usage figures are missing or older than the freshness limit, **When** a prompt is submitted, **Then** it is accepted with a visible warning (fail open: a broken guardrail never blocks work, but always says so).
5. **Given** the DeepSeek session, **When** any prompt is submitted, **Then** the guardrail does nothing.
6. **Given** Jean Claude wants to go past the budget for one urgent task, **When** he raises the threshold in the local config file, **Then** the next prompt is accepted; there is no hidden override.

---

### User Story 3 — Switching to DeepSeek loses nothing (Priority: P1)

Every finished task is ticked in `tasks.md` by whichever session built it, and work is committed locally at every green point. When the guardrail stops the subscription session, Jean Claude opens the DeepSeek terminal and pastes one line to continue from the first unticked task. The same works in the other direction when the budget resets.

**Why this priority**: the switch must cost under two minutes and no rework, or the guardrail will be bypassed in practice.

**Independent Test**: build two tasks of a real spec in the subscription session, simulate the budget stop, continue in the DeepSeek session with the one-line prompt; it picks up at task three with no repeated work.

**Acceptance Scenarios**:

1. **Given** the subscription session finished task T005 and `ruff` + `pytest` are green, **When** it moves on, **Then** T005 is ticked in `tasks.md` and committed locally before T006 starts.
2. **Given** T004 writes a test that is red by design until T005, **When** T004 ends, **Then** T004 is ticked but not committed; T004 and T005 are committed together once the suite is green.
3. **Given** the guardrail refused a prompt, **When** Jean Claude pastes the continuation line shown in the refusal message into the DeepSeek session, **Then** it resumes `/speckit-implement` at the first unticked task.
4. **Given** a task was interrupted by a real limit mid-turn, or the switch happened between a red-by-design task and its fix, **When** the DeepSeek session resumes, **Then** it first reports uncommitted changes and asks whether to keep or discard them before continuing.

---

### User Story 4 — Measure what it saves (Priority: P2)

Every session, on either builder, appends one line to a local, untracked log when it starts, with its builder label; subscription sessions also record the weekly and 5-hour usage, and a line each time the guardrail stops them. A one-command summary shows, per week, how many sessions ran on each builder and how often the guardrail stopped one. DeepSeek spend is noted by hand from the DeepSeek console.

**Why this priority**: the goal is to cut DeepSeek top-ups; that needs a before/after comparison, not a guess. Not needed to start using the guardrail.

**Independent Test**: after a week of use, the summary lists the sessions and guardrail stops with correct counts.

**Acceptance Scenarios**:

1. **Given** a week of sessions, **When** Jean Claude runs the summary, **Then** he sees counts per builder and guardrail stops for that week.

### Edge Cases

- **Usage credits (paid overflow) enabled on the account**: the guardrail cannot prevent paid usage past the real plan limit. Jean Claude keeps usage credits off (Assumptions). If the status-line input reports a spend-limit window, the status line shows `PAID OVERFLOW ON` in red.
- **Claude Desktop use during a coding session** raises the shared weekly figure; the guardrail stops coding earlier, which is intended.
- **First prompt of a new session**: no figures yet in this session; the guardrail uses the last recorded figures if fresh enough, otherwise fails open with a warning (US2-4).
- **Both terminals open at once**: allowed; each session behaves by its own builder.
- **A settings file sets an endpoint or key**: the plain `claude` session would silently become a non-subscription session. The status line shows the builder from the effective endpoint, so the label exposes it (US1).
- **Real limit hit mid-turn**: Claude Code stops on its own; US3-3 applies.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001** A status-line command (configured for the project) shows the builder label (`SUBSCRIPTION` / `DEEPSEEK`, derived from the effective endpoint setting), and for the subscription: 5-hour and weekly usage in percent, reset times, and the thresholds (US1).
- **FR-002** On each refresh in the subscription session, the status-line command records the latest usage figures and their reset times in a local untracked file.
- **FR-003** A prompt-submission hook in the subscription session refuses a new prompt when the latest fresh weekly figure is ≥ the weekly threshold or the 5-hour figure is ≥ the 5-hour threshold (US2-1, US2-2). The refusal message gives the figures, the reset time and the continuation line (US3-3).
- **FR-004** The hook ignores a window whose reset time has passed (US2-3), and fails open with a visible warning when figures are missing or older than the freshness limit (US2-4).
- **FR-005** In the DeepSeek session, the status line shows `DEEPSEEK` and the hook does nothing (US1-2, US2-5).
- **FR-006** Thresholds and the freshness limit live in a local untracked config file with defaults: weekly **60%**, 5-hour **85%** (PO, 2026-12-13; tuned after week one from the US4 log), freshness 30 minutes. Changing the file takes effect at the next prompt; no other override exists (US2-6).
- **FR-007** `CLAUDE.md` gains a "Builder sessions" section: the two terminals, Sonnet as default model in the subscription session (Opus only on Jean Claude's request), the commit rule (FR-008), the continuation line, and "never source `claude-deepseek.sh` or `.env` in the subscription terminal; never put an endpoint or key in a Claude Code settings file".
- **FR-008** Commit rule: during `/speckit-implement`, each session ticks every finished task in `tasks.md` and makes a local commit at every green point, i.e. whenever `ruff check .` and `python -m pytest tests/` are green (at least after each task that leaves the suite green). A task that is red by design is committed together with the task that makes it green (US3-1, US3-2). This respects Development Workflow step 3 of the constitution. Pushing stays as today (CI gate unchanged).
- **FR-009** On resume, the session checks for uncommitted changes first and asks before keeping or discarding them (US3-4).
- **FR-010** Local untracked usage log under `.claude/logs/`: every session logs its start with its builder label (subscription sessions with their usage figures), and every guardrail stop is logged; plus a one-command weekly summary counting sessions per builder and guardrail stops (US4).
- **FR-011** Constitution VII PATCH via `/speckit-constitution` as the first task (decision B, 2026-12-06): the provider-naming rule covers application runtime code; dev tooling under `.claude/` and `scripts/dev/` may name providers and their variables. `tests/test_guard_llm_provider.py` stays unchanged and green.
- **FR-012** The status line and hook are pure local scripts: no network call, no secret read or logged, no change to `ci_gate.py`, `lint_edited.py` or `stop_tests.py`.

### Key Entities

- **Builder session**: a Claude Code process, either `SUBSCRIPTION` or `DEEPSEEK`, identified by its effective endpoint.
- **Usage snapshot**: latest 5-hour and weekly percentages with reset times and the time recorded (FR-002).
- **Budget config**: thresholds and freshness limit (FR-006).
- **Usage log line**: one per session start or guardrail stop (FR-010).

## Non-goals

- No per-task handover between sessions (the 2026-12-06 design); deferred to a follow-up spec, to be considered only if the US4 measurement shows a need. Its decisions (VII amendment, stop-and-ask, commit discipline) are kept in this spec where they still apply.
- No router or proxy; no OpenRouter; no Anthropic API key; no subscription login outside first-party Claude Code.
- No automatic switching between sessions; Jean Claude switches by hand on the guardrail's message.
- No early-warning threshold before the hard stop (PO, 2026-12-13): the status-line percentages and Claude Code's own capacity warnings are enough for now; add one later only if the week-one log shows a need.
- No change to application code, `core/llm.py`, the pipeline's LLM provider, the API, the tracker or `web/`.
- No change to how specs are written in Claude Desktop.
- No guardrail for the Claude Desktop app's Code tab (the status line may not run there); the subscription build session is the VS Code terminal.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** Over the two weeks after rollout, DeepSeek spend is at most half of the baseline week (week of 2026-12-01; baseline from the DeepSeek console) (PO, 2026-12-13).
- **SC-002** Zero Anthropic charges outside the subscription in the same period (billing page checked).
- **SC-003** Coding never pushes the weekly usage past the threshold plus one turn's worth; Jean Claude's spec work in Claude Desktop is never blocked by a limit reached through coding.
- **SC-004** A switch from the subscription session to DeepSeek takes under two minutes and repeats no finished task (US3 test).
- **SC-005** In a seeded test, the guardrail refuses at the threshold, accepts after a reset or a raised threshold, does nothing in the DeepSeek session, and fails open with a warning when figures are missing.
- **SC-006** `ruff check .` and `python -m pytest tests/` stay green; the existing guard tests pass unchanged.

## Assumptions

- Claude Code on Jean Claude's Mac is logged in to his subscription (`/login`), and **usage credits are off** on the account (confirmed by Jean Claude, 2026-12-13), so the real plan limit stops Claude rather than billing extra.
- The DeepSeek key stays in the untracked `.env` used by `claude-deepseek.sh`, which sets its variables only for the process it starts.
- The status-line input carries the usage figures in the installed Claude Code version. If the spike (plan Phase B) shows it does not, that is a **PO decision point**, not an automatic continue: the options are a label-only status line with manual `/usage` checks, or waiting for a Claude Code version that provides the figures. US1-3 and US2-4 cover only figures that are occasionally missing, not a version that never sends them.
- Thresholds are tuned after the first week from the US4 log.
