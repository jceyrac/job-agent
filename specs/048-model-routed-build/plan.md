# Implementation Plan: Subscription-first build with a budget guardrail, DeepSeek as fallback

**Branch**: `048-model-routed-build` (does not exist yet; create from `main` before the first task) | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: `spec.md` (PO decisions folded in 2026-12-13) and `reviews/cto.md` (verdict changes-requested, blocking finding resolved by PO).

## Summary

Developer tooling only: one status-line script, one `UserPromptSubmit` hook, a shared pure-stdlib helper, a local budget config and usage snapshot/log, a weekly summary command, and a `CLAUDE.md` "Builder sessions" section, preceded by a PATCH amendment of Constitution VII. No application code, no runtime behaviour change, no new dependency, no network call, no secret read.

Design in one paragraph: Claude Code passes JSON to the status-line command on every refresh. The status-line script (a) labels the builder, (b) prints the usage, and (c) writes the latest `rate_limits` figures to an untracked snapshot file. The prompt hook reads that snapshot plus the budget config and decides allow / warn / refuse with a pure function. Both read the same two signals to know which builder they run in, and both do nothing user-visible in the DeepSeek session. Rollback = remove the `statusLine` and `UserPromptSubmit` entries from `.claude/settings.json`.

## Technical Context

**Language/Version**: Python 3.11, stdlib only, run with `.venv/bin/python` exactly like the existing hooks (`settings.json` pattern).

**Primary Dependencies**: none new (spec FR-012; `CLAUDE.md` dependency rule).

**Storage**: three small untracked local files under `.claude/` (see Paths). No DB, no `JobStorage`.

**Testing**: pytest in `tests/test_builder_guard.py`, same style as `tests/test_dev_hooks.py` (load the script via `importlib`, drive `run(payload)`, no subprocess, no network). Plus the SC-005 seeded scenario and one real week (Principle VI).

**Target Platform**: Jean Claude's Mac, VS Code integrated terminal, Claude Code 2.1.346 (installed; confirmed by `claude --version`). Not prod, not CI.

**Project Type**: dev tooling (hooks + scripts + docs).

**Performance Goals**: status line renders in well under 100 ms (it refreshes often); hook in under 1 s (it blocks prompt submission).

**Constraints**: fail open on every error (a broken guardrail never blocks work, but always says so); never print or log a key, token or endpoint credential; no change to `ci_gate.py`, `lint_edited.py`, `stop_tests.py`.

**Scale/Scope**: 1 user, 2 sessions, ~4 small files plus tests.

### Findings that shape the plan (checked against the repo on 2026-12-13)

- **Constitution is at 2.1.2**, not 2.1.1 as `CLAUDE.md` says. The PATCH therefore lands as **2.1.3**. (`CLAUDE.md` header "v2.1.1" is stale; fix it inside the `CLAUDE.md` task, one word.)
- **The guard test does not scan `.claude/` or `scripts/`.** `tests/test_guard_llm_provider.py` walks only `core/`, `tracker_views/`, `tracker.py`, `docker-compose.yml`, `.env.example`. So the PATCH is a text alignment: the amended rule says what the guard already enforces. The guard test stays unchanged and green (FR-011), and the new scripts will not trip it.
- **`claude-deepseek.sh` is gitignored** and sets `ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL=deepseek-v4-pro` for the process it starts only. Those are the session-detection inputs.
- **No `statusLine` exists** in project, local or user settings, so there is nothing to override. A user-level `statusLine` would be overridden by the project one; spike checks precedence.
- **`.gitignore`** is `.claude/*` + `!.claude/settings.json` + `!.claude/hooks/`: scripts in `.claude/hooks/` are tracked with no `.gitignore` change; config, snapshot and logs are untracked by default.
- **Working tree is not clean** (unrelated: 048 spec edits, `.specify/feature.json`, `web/src/styles/app.css`) and the current branch is `050-structured-job-sections`. The first task must create branch `048-model-routed-build` and carry only the 048 files; `web/src/styles/app.css` belongs to 050 and must not be swept in.

## Constitution Check

*Gate: passes before Phase 0; re-checked after design (below).*

| Principle | Verdict |
|---|---|
| I, III, IV, VIII, IX, X | n/a (no ingestion, profile, LLM prose, scraper, scoring, catalogue) |
| II Two improvement paths | Code path (scripts + tests). Uses spec path in full. |
| V Surgical change | New files only; the only edits to existing files are `.claude/settings.json` (two entries), `CLAUDE.md` (one section + stale version word), constitution (PATCH). Non-goals explicit in spec. |
| VI Empirical validation | Spike before build; SC-005 seeded test; one real week with the US4 log. |
| VII Security first | **Needs the PATCH** (Phase A, scoping only). The status line and budget hook read no secret value, log none, make no network call (FR-012, this spec only, not a constitution clause). The status line only tests *whether* an endpoint variable is set and which host it names, never prints credentials. |
| XI Progressive migration | App unaffected. Rollback = remove two settings entries. |
| Development Workflow step 3 | Respected: FR-008 commits at green points only; this plan's own commits keep `ruff check .` and `pytest` green. |

**Complexity Tracking**: no violations. (The PATCH resolves a mismatch, it does not waive a rule.)

## Paths

| Path | Tracked | Purpose |
|---|---|---|
| `.claude/hooks/builder_common.py` | yes | Pure stdlib helpers: `detect_builder`, `load_config`, `load_snapshot`, `decide`, `format_*`. Single source of the decision logic. |
| `.claude/hooks/statusline.py` | yes | Status-line command (FR-001, FR-002). |
| `.claude/hooks/budget_guard.py` | yes | `UserPromptSubmit` hook (FR-003 to FR-005). |
| `.claude/settings.json` | yes | Add `statusLine` and `UserPromptSubmit` entries (same `.venv/bin/python` command pattern as existing hooks). |
| `.claude/budget.json` | no | Thresholds + freshness (FR-006). Created with defaults by the status line on first run if absent; Jean Claude edits it by hand. |
| `.claude/logs/usage_snapshot.json` | no | Latest 5-hour / weekly figures, reset times, `recorded_at`, builder, session id (FR-002). |
| `.claude/logs/builder_usage.jsonl` | no | One line per session start and per guardrail stop (FR-010). |
| `scripts/dev/__init__.py`, `scripts/dev/usage_summary.py` | yes | Weekly summary, run as `python -m scripts.dev.usage_summary` (module launch rule, `core/paths.py` rule N/A: dev tooling resolves `.claude/` from `CLAUDE_PROJECT_DIR`, falling back to the repo root of the script). |
| `tests/test_builder_guard.py` | yes | Unit tests (decision logic, detection, config, snapshot, log, summary). |
| `CLAUDE.md` | yes | "Builder sessions" section (FR-007) and plan pointer. |
| `.specify/memory/constitution.md` | yes | VII PATCH 2.1.2 → 2.1.3. |

`scripts/dev/` is created by this spec (FR-011 already names it); it is the home for dev-only tooling that may name providers.

## Session detection (FR-001, FR-005; cto should-fix)

Both scripts inherit the Claude Code process environment, so the variable set by `claude-deepseek.sh` is reliable. Two independent signals, one pure function `detect_builder(env, model_id) -> SUBSCRIPTION | DEEPSEEK | UNKNOWN`:

1. **Endpoint signal**, evaluated in this precedence (the DeepSeek session itself sets `ANTHROPIC_AUTH_TOKEN`, so the token alone proves nothing; cto plan review):
   1. `ANTHROPIC_BASE_URL` host contains `deepseek` → `DEEPSEEK` (token present or not).
   2. `ANTHROPIC_BASE_URL` set to any other host except `api.anthropic.com` → `UNKNOWN` (foreign gateway).
   3. No custom endpoint (unset, or `api.anthropic.com`) and `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` set → `UNKNOWN` with the reason (API billing or gateway token: it would silently bill instead of using the plan).
   4. No custom endpoint, neither variable set → subscription-side.
2. **Model signal**: `model.id` from the status-line input (or hook input if present): starts with `claude` → subscription-side; contains `deepseek` → `DEEPSEEK`.

Rule: both signals agree → that label; only one signal available → that label; they disagree or neither is available → `UNKNOWN`. In `UNKNOWN` the status line shows `BUILDER UNKNOWN` in red with the reason, and the hook **fails open with a warning** (it must not block on a label it cannot trust, and must not stay silent either). `DEEPSEEK` → hook exits 0, no output.

Edge case from the spec (a settings file silently pointing the plain `claude` session at another endpoint) is exposed by the label because the env signal reads the *effective* process environment; the spike also checks whether a settings-file `env` block is visible to hooks/status line in the same way.

## Decision logic (FR-003, FR-004, FR-006; pure function, unit-tested)

`decide(snapshot, config, builder, now) -> Decision(action, message, figures)` with `action ∈ {allow, warn, refuse}`.

- `DEEPSEEK` → `allow`, no message.
- `UNKNOWN` builder → `warn` ("builder unknown, guardrail not applied").
- Snapshot missing, unreadable, from another session family, or `now - recorded_at > freshness` (default 30 min) → `warn` ("usage unknown, check /usage").
- For each window (`five_hour`, `seven_day`): if `resets_at <= now` → ignore this window's stored figure (the limit has reset); if absent → ignore.
- Weekly figure ≥ weekly threshold (default 60) **or** 5-hour figure ≥ 5-hour threshold (default 85) → `refuse`. Message: figures, thresholds, reset time of the blocking window, the config file path to raise a threshold, and the one-line continuation prompt for the DeepSeek terminal (below).
- Otherwise `allow`.
- Config errors (missing key, bad type, non-numeric) → defaults + `warn`, never an exception.
- Any unexpected exception in the hook → exit 0 with a warning (fail open).

**One-turn overshoot is inherent** (cto): the figures refresh only after a response and the hook checks before a prompt, so a long turn can cross the threshold. SC-003 already says "threshold plus one turn"; the 60% weekly default carries the headroom. The refusal message says so in one clause, and the plan does not try to interrupt a running turn (US2: the running turn is never interrupted).

**Continuation line** (US3-3), shown in every refusal and documented in `CLAUDE.md`:

> `./claude-deepseek.sh` then paste: `Continue /speckit-implement for the current spec at the first unticked task in tasks.md. First run git status and report uncommitted changes; ask me whether to keep or discard them before doing anything else.`

This single line also delivers FR-009 (uncommitted-change check on resume) and covers a mid-turn real-limit stop and the switch between a red-by-design task and its fix (US3-4).

## Phases

Order is the order requested by the PO. Each phase leaves the repo green.

### Phase A — Constitution VII PATCH (FR-011) — first task, via `/speckit-constitution`

- Invoke `/speckit-constitution` once, with a narrow instruction: PATCH 2.1.2 → 2.1.3, Principle VII only. The sentence "Aucun autre fichier ne nomme un fournisseur LLM." becomes: no file of the **application runtime code** other than `core/llm.py` names an LLM provider; developer tooling under `.claude/` and `scripts/dev/` MAY name providers and their variables, and MUST NOT output or log secret values. **Scoping only** (cto plan review, blocking): the amendment adds no network clause, because `.claude/hooks/ci_gate.py` calls `gh` and would be non-compliant on day one. "No network call, no secret read" stays in FR-012 of this spec, for the status line and the budget hook only. Update the Sync Impact Report (version line, bump rationale: PATCH, no principle changes meaning; modified section VII).
- Skill output must also keep the templates in sync (the skill checks `.specify/templates/`); no template change is expected.
- Align `CLAUDE.md`: the "No file other than `core/llm.py` names an LLM provider" bullet gets the same scoping, and "constitution … v2.1.1" becomes v2.1.3.
- **Gate**: `python -m pytest tests/test_guard_llm_provider.py` unchanged and green; `ruff check .` green. Commit alone (docs only).
- This plan does **not** run the amendment; it is T001 of the task list, per instruction.

### Phase B — Spike (go/no-go before any build)

Throwaway; the stdin dump goes to `/tmp` (outside the repo), is deleted after `research.md` is written, and `research.md` records field names, units and presence only, never raw values (cto plan review). Nothing else is committed. On Claude Code 2.1.346, in a VS Code terminal, plain `claude` logged in to the subscription:

1. **Status-line input**: a status-line command that dumps its stdin JSON (redacted of anything key-like) to a scratch file. Record: is `rate_limits.five_hour.used_percentage` / `seven_day.used_percentage` / `resets_at` present, in which units (percent 0–100 vs fraction, `resets_at` epoch seconds vs ISO), when (after first response only?), refresh cadence, and whether `model.id` and `session_id` are present. Also record what the input looks like in the DeepSeek session (`./claude-deepseek.sh`): absent `rate_limits` expected.
2. **Prompt refusal**: a `UserPromptSubmit` hook, once with exit code 2 + stderr message, once with JSON `{"decision":"block","reason":…}`. Record: is the prompt refused, is the message visible to the user in the terminal, is the typed prompt kept or erased, is the turn not started. Also: how to show a **non-blocking warning** to the user (candidate: JSON `systemMessage` on exit 0) vs text that only reaches the model (plain stdout is injected as context, not shown), which determines how fail-open warnings are surfaced (FR-004, US2-4).
3. **Environment visibility**: does the hook process see `ANTHROPIC_BASE_URL` / `ANTHROPIC_MODEL` from `claude-deepseek.sh`, and from a settings `env` block; is `CLAUDE_PROJECT_DIR` set for the status line as for hooks.
4. **Precedence**: project `statusLine` vs a user-level one (none today).

**Go criteria**: (1) `rate_limits` present for the subscription session and (2) a prompt can be refused with a visible message.
**Fallbacks decided now so the spike result needs no new spec round**:
- `rate_limits` absent in 2.1.346 → no guardrail data source; stop and report to Jean Claude (the spec's Assumptions already say US1-3/US2-4 keep the setup usable; the PO decides whether to ship a label-only status line plus manual `/usage` or wait for a version).
- Refusal by exit code 2 invisible but JSON `decision: block` visible (or vice versa) → use whichever works; the decision function is unchanged.
- No way to show a user-visible warning on an allowed prompt → surface fail-open warnings in the status line only (red `GUARDRAIL OFF: <reason>`), and keep the hook silent on allow.

### Phase C — Status line (FR-001, FR-002, US1)

`.claude/hooks/statusline.py` reads the JSON from stdin, calls `detect_builder`, prints one line, and writes the snapshot atomically (temp file + `os.replace`, mode 0600). Never prints the endpoint URL's credentials; for `UNKNOWN` prints the host only.

- Subscription: `SUBSCRIPTION | 5h 42% (resets 14:30) ≤85 | week 31% (resets Fri 09:00) ≤60`. The cto nice-to-have "budget left" number is declined (analyze A1, 2026-12-13): the two percentages with their thresholds already show it.
- DeepSeek: `DEEPSEEK` and the model, nothing else; no snapshot written.
- Unknown figures: `usage: unknown — check /usage` (US1-3). Either window may be absent; render what exists.
- `PAID OVERFLOW ON` in red if the spike shows an extra-usage / spend-limit window in the input (spec edge case); otherwise this item is a documented no-op.
- Creates `.claude/budget.json` with the defaults (weekly 60, 5-hour 85, freshness 30 min) when absent, so Jean Claude has a file to edit (mode 0600, like the snapshot; one log line records the creation and its path). Reads it at every refresh (takes effect at once).
- Any exception → prints `statusline error: <type>` and exits 0.
- Appends the session-start log line the first time it sees a new `session_id` in subscription mode (state kept in the snapshot), which avoids adding a `SessionStart` hook. Spike item 1 confirms `session_id` is in the input; if not, fall back to a `SessionStart` hook entry.
- `settings.json` gains `"statusLine": {"type": "command", "command": "\"$CLAUDE_PROJECT_DIR\"/.venv/bin/python \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/statusline.py"}`.

### Phase D — Prompt hook with unit tests (FR-003 to FR-006, US2, SC-005)

`.claude/hooks/budget_guard.py`: reads the hook JSON, `detect_builder`, `load_snapshot`, `load_config`, `decide`; refuses by the mechanism the spike validated; on a refusal appends one `guardrail_stop` line to the usage log; otherwise exits 0. Exit code convention follows `contracts/hooks.md` (0 pass, 2 blocking, other = non-blocking). `settings.json` gains a `UserPromptSubmit` entry with a short timeout (5 s).

Tests first (`tests/test_builder_guard.py`), seeded, no real clock (inject `now`), no subprocess, no network:

- weekly at/above threshold → refuse; just below → allow (SC-005)
- 5-hour at/above → refuse, message contains the reset time
- window with `resets_at` in the past → ignored → allow (US2-3)
- snapshot missing / unreadable / stale → allow + warn, never raise (US2-4)
- raising the threshold in the config → next decision allows (US2-6)
- `DEEPSEEK` → allow, no message, no log line (US2-5)
- `UNKNOWN` (disagreeing signals, API-key mode, foreign host) → allow + warn
- config corrupt / partial → defaults + warn
- `detect_builder` table test over env × model id combinations
- refusal message contains figures, thresholds, reset, config path, continuation line
- no key-like string ever appears in output or log (seed `ANTHROPIC_AUTH_TOKEN=secret-xyz`; assert absent from stdout, stderr, snapshot, log)
- statusline: renders each US1 acceptance scenario from a fixture JSON; snapshot written atomically and not written for DeepSeek

The existing hook tests (`tests/test_dev_hooks.py`) and guard tests must still pass untouched.

### Phase E — `CLAUDE.md` "Builder sessions" section (FR-007, FR-008, FR-009)

Short section, placed after "Infrastructure". Content: the two terminals (`claude`; `./claude-deepseek.sh`); Sonnet default in the subscription session, Opus only on request; the commit rule verbatim from FR-008 (tick every task; commit at every green point = `ruff check .` + `pytest` green; red-by-design task committed with the task that fixes it; pushing and the CI gate unchanged); the continuation line; the resume check (FR-009); "never source `claude-deepseek.sh` or `.env` in the subscription terminal; never put an endpoint or key in a Claude Code settings file"; where the budget config lives and that raising it is the only override. Also: the `SPECKIT` plan pointer moves to this plan, and the stale constitution version is corrected (Phase A already did this if bundled).

### Phase F — Usage log and weekly summary (FR-010, US4)

- Log format (`.claude/logs/builder_usage.jsonl`, one JSON object per line, no secrets): `{"ts": ISO, "event": "session_start" | "guardrail_stop", "builder": …, "five_hour_pct": …, "seven_day_pct": …, "session_id": …}`.
- `python -m scripts.dev.usage_summary [--weeks N]` prints, per ISO week: subscription sessions, DeepSeek sessions (DeepSeek sessions are counted only if the status line logs them: decision here is to log a `session_start` for DeepSeek too, without figures, so the "per builder" count in US4-1 works), guardrail stops, peak weekly %. A line reminds Jean Claude to note DeepSeek spend by hand from the console (SC-001 baseline: week of 2026-12-01).
- Tests: summary over a seeded JSONL (week bucketing, empty log, malformed line skipped).

### Phase G — Verification and evals gate

- `ruff check .` and `python -m pytest tests/` green.
- **Evals gate (light, tooling spec, protocol §6)**: the pre-implementation gate on spec + plan + tasks runs **before T001** (tasks.md T000, analyze I1); the post-implementation run against the acceptance criteria is T025 and must PASS before the release (T026). Both run in the Claude Desktop Project and write `specs/048-model-routed-build/reviews/evals.md`. The cto plan review is done (`reviews/cto.md`).
- Manual SC-004 run: build two tasks of a real spec in the subscription session, force the stop by setting a threshold below current usage, continue in DeepSeek with the pasted line; confirm no repeated task and the uncommitted-change prompt.
- After rollout: week-one review of the log to tune thresholds (FR-006), SC-001/SC-002 checks at two weeks (DeepSeek console; Anthropic billing page).

## Project Structure

### Documentation (this feature)

```text
specs/048-model-routed-build/
├── spec.md
├── plan.md              # this file
├── research.md          # created by the Phase B spike (results only)
├── checklists/requirements.md
├── reviews/cto.md       # + evals.md when the gate runs
└── tasks.md             # /speckit-tasks (not created here)
```

No `data-model.md`, `contracts/` or `quickstart.md`: the entities (builder session, usage snapshot, budget config, log line) are the small JSON shapes above and the hook exit-code contract is the existing `contracts/hooks.md` of spec 044b; the SC-004/SC-005 runs in Phase G are the quickstart.

### Source Code (repository root)

```text
.claude/
├── settings.json               # + statusLine, + UserPromptSubmit
├── hooks/
│   ├── builder_common.py       # new, tracked
│   ├── statusline.py           # new, tracked
│   └── budget_guard.py         # new, tracked
├── budget.json                 # untracked (thresholds)
└── logs/                       # untracked (snapshot + jsonl)
scripts/dev/
├── __init__.py
└── usage_summary.py
tests/test_builder_guard.py
CLAUDE.md                       # + Builder sessions
.specify/memory/constitution.md # VII PATCH 2.1.3
```

**Structure Decision**: dev tooling beside the existing hooks; shared pure logic in one module so the status line and the hook cannot disagree about builder detection or thresholds.

## Risks and open points for review

1. **`rate_limits` availability** is the single point the whole design rests on (spike gate). If absent in 2.1.346 the spec's graceful path applies and the PO decides.
2. **Plain `claude` with an API key or a settings-file endpoint** would silently stop being "the subscription"; detection reports `UNKNOWN` instead of trusting it.
3. **Overshoot by one turn**, and **Claude Desktop usage** moving the shared weekly figure, are intended behaviours, documented not fixed.
4. **Branch hygiene**: T001 moves exactly the uncommitted 048 files (`CLAUDE.md` pointer, `.specify/feature.json`, the 048 spec files, `plan.md`, `tasks.md`) to a new `048-model-routed-build` branch, with `git status` shown before the first commit; `web/src/styles/app.css` stays on 050, and the 050 pointer is restored on 050 if that work resumes first.
5. **Choices I made that the spec left open** (redirect if you disagree): session-start logging piggybacks on the status line instead of a `SessionStart` hook; DeepSeek sessions also get a `session_start` line so US4 can count per builder; `ANTHROPIC_API_KEY` presence is treated as `UNKNOWN`; the continuation line text above; `.claude/budget.json` is auto-created with defaults; the summary lives at `scripts/dev/usage_summary.py`.

## Post-design Constitution Check

Unchanged from the table above: after Phase A the only open VII point is closed; no new dependency, no network, no secret handling beyond testing whether an env variable is set. Pass.
