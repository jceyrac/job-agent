---
feature: 048-model-routed-build
agent: cto
stage: specify
verdict: changes-requested
confidence: medium
skills_used: [team-protocol, speckit-checklist]   # speckit-plan/-analyze n/a: no plan.md or tasks.md yet
---
## Summary
The shape is right: DeepSeek keeps the session, a separate first-party Claude Code run builds tagged tasks, nothing touches app code. One requirement breaks the flow as written (US3-2 vs the normal implement loop), and two guarantees are weaker than the spec claims (subscription-only, hooks in headless). Constitution VII needs a PO decision before the worker is tracked. Estimate: 1–2 days including a half-day spike on headless behaviour.

## Findings
**Blocking**
- **Dirty-tree refusal blocks almost every run** (US3-2, FR-005). During `/speckit-implement` the DeepSeek session leaves earlier `[→ds]` tasks uncommitted, so the tree is dirty when it reaches a `[→claude]` task. Fix: before each handover the session makes a local checkpoint commit on the spec branch; the worker refuses only if changes remain after that. Scope check (FR-008) then diffs against that commit. Reversible detail; I recommend it.

**Should-fix**
- **Subscription-only is not guaranteed by clearing the shell env** (FR-004). A settings-file `env` block wins over shell exports, so any `ANTHROPIC_BASE_URL` / token placed in `.claude/settings.local.json` (or `~/.claude/settings.json`) would silently send the "Claude" run to DeepSeek or another endpoint. Add: DeepSeek settings live only in the shell (`claude-deepseek.sh`), never in a settings file; the worker refuses to start if any settings file in scope sets an endpoint or key. Clear also the model-alias variables (`ANTHROPIC_MODEL`, `ANTHROPIC_DEFAULT_*_MODEL`, `CLAUDE_CODE_SUBAGENT_MODEL`).
- **Least privilege for the headless run** (VII). A non-interactive run needs an explicit permission mode and tool allow-list (read/edit files, `pytest`, `ruff`, `git status/diff`). Never a skip-all-permissions flag. Add as an FR.
- **Hooks in headless mode are unverified** (FR-006). The Stop hook's "block once" (`.claude/hooks/stop_tests.py`, exit 2) must be proven to fire under `-p`; plan a spike before T001. Keep the worker's own test run as a backstop regardless.
- **Outcome must be derived deterministically** (IV in spirit). `out-of-scope` and changed files come from git; `done`/`failed` from exit codes and a test run by the worker; only `needs-input` may come from Claude's text (fixed marker line). The report must not trust Claude's prose for control flow.
- **Wall-clock limit.** The DeepSeek session calls the worker through its Bash tool, which has a capped timeout (max 10 min). A longer Claude task would be killed mid-edit. Add: a time cap per run, or detached run with a status file the session polls.

**Nice-to-have**
- Log under `.claude/logs/` (already ignored by `.claude/*`).
- An optional `[→claude:opus]` tag later; default to the subscription's standard model to save credit.

## Constitution Check (spec stage)
I, III, VIII–X: n/a (no app or data change). II: code path, dev tooling only; fine. IV: see "deterministic outcome" above. V: non-goals explicit; good. VI: 036b trial is the empirical check. VII: see PO decision 1, plus least-privilege permissions. XI: app unaffected; rollback = stop tagging (`[→ds]` default), no flag needed.

## Needs PO decision
1. **Where the worker lives (FR-013).** Options: (A) untracked under `.claude/` — zero governance cost, but invisible and unversioned; (B) tracked under `scripts/dev/` + PATCH amendment scoping VII to application runtime code (the guard test already scans only runtime code); (C) tracked, provider names read from env — keeps the letter, but contorted. **My recommendation: B**, via `/speckit-constitution`. It is the durable option and states what VII has always meant (egress of the app).
2. **Credit exhausted (FR-010).** **My recommendation: (A) stop and ask.** (B) silently changes the builder of a task you tagged for quality reasons; (C) can stall a spec for weeks.
3. **Checkpoint commit before each handover** (blocking finding). Recommend yes.

## Hand-offs
- To pm-twin: predict Jean Claude's answers on FR-010 and the SC-004 target (≤ 1 in 4).
- To evals: gate is not mandatory for tooling specs (protocol §6), but this changes how every spec is built; I recommend a light gate before `/speckit-implement`.

## Skill proposals
none

## PO decisions (2026-12-06, recorded by the main session)
Jean Claude accepted all three recommendations: (1) B — worker tracked under `scripts/dev/`, Constitution VII PATCH via `/speckit-constitution`; (2) A — stop and ask on credit exhaustion; (3) checkpoint commit before each handover. All should-fix items folded into spec.md as FR-014 to FR-018.
