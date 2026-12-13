---
feature: 048-model-routed-build
agent: cto
stage: specify (rewrite of 2026-12-13; supersedes the 2026-12-06 review, see History)
verdict: changes-requested
confidence: medium
skills_used: [team-protocol, speckit-checklist]   # speckit-plan/-analyze n/a: no plan.md or tasks.md yet
---
## Summary
Much better fit than the per-task worker: it moves whole sessions onto capacity Jean Claude already pays for, with three small local scripts and no new dependency. One rule conflicts with the constitution (commit per task vs "green suite before any commit touching Python"). The rest is plan-level detail. Estimate: 0.5–1 day, including a short spike on the status-line input and the prompt hook.

## Findings
**Blocking**
- **Commit per task vs Development Workflow step 3** (FR-008, US3-1). The constitution requires `ruff check .` and `pytest` green before any commit that touches Python. SpecKit task lists often have tests-first tasks that are red by design, so "commit after every task" either breaks the rule or forces skipping tests. Fix: tick every task in `tasks.md`; commit at every green point (at least after each task that leaves the suite green); a red-by-design task is committed together with the task that makes it green. FR-009 (check uncommitted changes on resume) already covers the gap between commits.

**Should-fix**
- **Session detection** (FR-001, FR-005). Hooks and the status line inherit the Claude Code process environment, so the endpoint variable set by `claude-deepseek.sh` is a reliable signal; the model id in the status-line input is a good second signal. State both in the plan; label `UNKNOWN` (and let the hook fail open) if they disagree.
- **Prompt-hook semantics.** The plan must confirm on the installed version that a prompt-submission hook exiting with the blocking code refuses the prompt and shows its message, and that the status-line input carries `rate_limits` (one bug report says it went missing in one version). Spike before building.
- **One-turn overshoot is inherent.** Figures refresh only after a response, and the hook checks before a prompt; a long turn can pass the threshold. SC-003 already allows "threshold plus one turn"; keep thresholds with headroom (the proposed 60% weekly does).
- **Where the files live.** `.gitignore` tracks only `.claude/settings.json` and `.claude/hooks/`. Put the status-line script in `.claude/hooks/` (tracked, no `.gitignore` change); keep the budget config and log under `.claude/` (untracked by default). Name both paths in the plan.
- **Tests.** The hook's decision logic (threshold, reset passed, stale, missing, DeepSeek session) is pure and should have unit tests in `tests/`, like the existing hooks (spec 044b).

**Nice-to-have**
- Show "budget left until reset" as a single number in the status line; easier to read than two percentages.

## Constitution Check (spec stage)
I, III, IV, VIII–X: n/a. II: code path, dev tooling. V: three small scripts plus a `CLAUDE.md` section; non-goals explicit. VI: seeded guardrail test (SC-005) plus one real week. VII: PATCH still needed (variable names contain provider names); no network, no secrets read (FR-012). XI: app unaffected; rollback = remove the hook entry from `settings.json`.

## Needs PO decision
1. **Commit rule** (blocking finding): "tick every task, commit at every green point". **Recommend yes.**
2. **Thresholds** (FR-006): weekly 60%, 5-hour 85%. **Recommend as proposed**, tuned after week one.
3. **SC-001 target**: DeepSeek spend at most half of the baseline week. **Recommend as proposed.**

## Hand-offs
- To pm-twin: none needed; the open items are values Jean Claude has already discussed.
- To evals: optional light gate (tooling spec, protocol §6), recommended because it changes every build session.

## Skill proposals
none

## PO decisions (2026-12-13, recorded by the main session)
Jean Claude accepted all three recommendations: commit at every green point (folded into FR-008 and US3), thresholds 60% weekly / 85% 5-hour (FR-006), SC-001 target ≤ half of the baseline week. He confirmed usage credits are off on his account. The blocking finding is resolved.

---

# Plan review (2026-12-13)

```
feature: 048-model-routed-build
agent: cto
stage: plan
verdict: changes-requested (1 blocking, cheap to fix)
confidence: high
skills_used: [team-protocol, speckit-plan, speckit-checklist]   # speckit-analyze: no tasks.md yet
```

## Summary
Solid plan: shared pure decision module, tests first, spike with go/no-go and pre-decided fallbacks, rollback = two settings entries. Repo facts check out (`tests/test_dev_hooks.py`, `specs/044b-dev-quality-gates/contracts/hooks.md`, `.gitignore` exceptions, guard-test scope). One wording problem in the Phase A amendment would put an existing hook in violation of the constitution. Estimate unchanged: 0.5–1 day, plus the spike.

## Findings
**Blocking**
- **Phase A amendment text vs `ci_gate.py`.** The proposed VII wording says dev tooling under `.claude/` "MUST NOT … make network calls". `.claude/hooks/ci_gate.py` calls `gh run list` (GitHub API) on every gated command, so the amendment would make an existing, required hook non-compliant on day one. Fix: keep the constitution PATCH to the scoping only (the provider-naming rule covers application runtime code; dev tooling under `.claude/` and `scripts/dev/` may name providers and their variables, and MUST NOT output or log secret values). Leave "no network call" where it belongs: FR-012 of this spec, for the status line and budget hook only.

**Should-fix**
- **Detection table for `ANTHROPIC_AUTH_TOKEN`.** The plan says API key set *and* auth token set make the session non-subscription. The DeepSeek session itself sets `ANTHROPIC_AUTH_TOKEN`, so state the precedence explicitly: endpoint host first (deepseek host + token → `DEEPSEEK`); no custom endpoint + `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` → `UNKNOWN` (API billing or foreign gateway). Add these rows to the `detect_builder` table test.
- **Uncommitted 048 edits on branch 050.** `CLAUDE.md` (plan pointer), `.specify/feature.json` and the 048 spec files are uncommitted on `050-structured-job-sections`. T001 must move exactly these to the new 048 branch (and restore the 050 pointer on 050 if 050 work resumes first); `web/src/styles/app.css` stays on 050. Make it an explicit checklist in T001, with `git status` shown before the first commit.
- **Spike scratch output.** The stdin dump of the status-line input must go outside the repo (e.g. `/tmp`) and be deleted after `research.md` is written; record only field names, units and presence in `research.md`, never raw values.

**Nice-to-have**
- `budget.json` auto-creation: write it with mode 0600 like the snapshot, and log one line when it is created so Jean Claude knows where to edit.
- Run the after_plan agent-context hook: not needed, the plan already moved the `CLAUDE.md` pointer.

## Constitution Check (plan stage)
Plan's table is correct. I–IV, VIII–X n/a. V: new files + two settings entries + one `CLAUDE.md` section + PATCH; surgical. VI: spike, SC-005 seeded tests, one real week. VII: closed by the PATCH once the blocking wording fix is applied; FR-012 enforced by the no-secret test. XI: app unaffected. Development Workflow step 3: respected (FR-008).

## Needs PO decision
- None new. The open choices the plan lists (status-line session-start logging, DeepSeek start lines, API key → `UNKNOWN`, continuation line, auto-created `budget.json`, `scripts/dev/usage_summary.py`) are reversible details; I agree with all of them.

## Hand-offs
- To main session: apply the blocking fix to plan.md Phase A, add the three should-fix items to the task list at `/speckit-tasks`.
- To evals: light gate after `/speckit-tasks` + `/speckit-analyze`, as planned in Phase G.

## History
- 2026-12-06: review of the per-task worker design (verdict changes-requested). PO accepted all recommendations: VII PATCH (B), stop-and-ask on credit exhaustion, checkpoint commits. The design was replaced on 2026-12-13; the VII PATCH and the no-paid-fallback rule carry over into the rewrite.
