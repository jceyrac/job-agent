# Research: spike results (T003–T006)

**Date**: 2026-12-13/14 · **Claude Code**: 2.1.346 · **Method**: throwaway status-line and `UserPromptSubmit` probes in `.claude/settings.local.json` (untracked), dumps in `/tmp/048-spike/` (outside the repo). **This file records field names, units and presence only, never raw values.** The scratch files and the temporary settings entries are removed after the retest below (T006 clean-up).

## 1. Status-line input (T003)

Sessions observed: two plain `claude` (subscription) terminals/sessions and two `./claude-deepseek.sh` sessions.

| Item | Subscription session | DeepSeek session |
|---|---|---|
| `rate_limits` object | **present**, but only **after the first response** (the first refreshes of a new session had no `rate_limits`) | **absent in every refresh** |
| `rate_limits.five_hour.used_percentage` | present; **integer, percent 0–100** | absent |
| `rate_limits.five_hour.resets_at` | present; **integer, epoch seconds** | absent |
| `rate_limits.seven_day.used_percentage` / `.resets_at` | present; same types and units | absent |
| other windows (extra usage / spend limit / overage) | **none seen**; no key matching overage, extra usage, spend or credit in any dump (usage credits are off on this account, so this is expected, not proof the field never exists) | n/a |
| `model.id` | present (`claude-…` family) | present (`deepseek-…` family) |
| `session_id` | present (string) | present |
| `workspace.project_dir`, `cwd`, `version` | present | present |
| `prompt_id`, `session_name` | present in newer sessions | `prompt_id`, `session_name` present in one of the two (the first refresh of a session lacked them) |

Refresh cadence: **event-driven, not periodic.** Refreshes come in bursts around a turn (sub-second to a few seconds apart) and nothing arrives while the session is idle (observed idle gaps of roughly 8 and 10 minutes with no refresh). Consequences for the design:
- the snapshot is as old as the last turn; after a long idle the first prompt can find a snapshot older than the 30-minute freshness limit and gets the fail-open warning (expected behaviour, US2-4);
- the first refresh of a brand-new session has no `rate_limits` (hence "first prompt of a new session" in the spec's edge cases).

## 2. Prompt hook input and refusal (T004)

`UserPromptSubmit` stdin JSON keys: `cwd`, `hook_event_name`, `permission_mode`, `prompt`, `prompt_id`, `session_id`, `transcript_path` (and `scratchpad_dir` in newer sessions). **There is no `model` / model id in the hook input** and **no `rate_limits`**.
- Plan consequence: the hook cannot use the model-id signal directly. It detects the builder from the **environment** (endpoint variables) and may cross-check the `model.id` / builder label recorded by the status line in the snapshot (same `session_id`). If the snapshot has no matching session, the model signal is "unavailable" and the env signal alone decides (rule "only one signal available → that label" already in the plan).
- The hook input contains the user's prompt text: the guard must never log or echo it.

Refusal, **exit code 2 + stderr message: works.** The prompt is refused, the turn does not start, and Claude Code shows a block banner with the hook command, the stderr text and the original prompt text. No model response is produced for a refused prompt.

**Not tested (typo in the mode switch; the probe stayed in `exit2` for the whole run):**
- JSON `{"decision":"block","reason":…}` (mode `block`)
- non-blocking warning via JSON `systemMessage` on exit 0 (mode `warn`)
- plain stdout on exit 0 (mode `stdout`)
- whether the typed prompt is kept in the input box or cleared after a refusal (the banner re-displays it).
These matter only for how the **fail-open warning** is shown on an *allowed* prompt (FR-004, US2-4). Fallback already decided in the plan: if no user-visible warning is possible on an allowed prompt, the warning is shown in the status line only (`GUARDRAIL OFF: <reason>`) and the hook stays silent on allow. A short retest (below) would settle it.

## 3. Environment and precedence (T005)

- Hook and status-line processes **see** the variables set by `claude-deepseek.sh` in the DeepSeek session: endpoint variable set (host class: deepseek), auth-token variable set, model variable set. In the subscription session none of the three is set (booleans only recorded, no values).
- `CLAUDE_PROJECT_DIR` is set for **both** the status line and the hook, in both sessions.
- The probe was also active in a third, Claude Code session on this repo (the one doing the spike); it saw no endpoint variables, as expected.
- Settings-file `env` block visibility: not tested (no such block exists in this repo; plan rule stays: never put an endpoint or key in a settings file).
- Project vs user-level `statusLine` precedence: **not applicable**, no user-level `statusLine` exists.
- The status line in the DeepSeek session also receives the full normal input (no `rate_limits`), so `DEEPSEEK` can be told from the endpoint and model signals without any usage field.

## 4. Verdict against the plan's go criteria

| Criterion | Result |
|---|---|
| (1) `rate_limits` present for the subscription session | **Met** (after the first response; integer percent and epoch-second resets for the 5-hour and weekly windows) |
| (2) a prompt can be refused with a visible message | **Met** (exit code 2 + stderr) |

**Verdict: GO**, accepted by Jean Claude on 2026-12-14 (retest skipped). Design adjustments implied, none requiring a new spec round:
1. Builder detection in the **hook**: environment signal (+ model id from the status-line snapshot when the `session_id` matches); the hook input carries no model id.
2. Refusal mechanism: **exit code 2 with the message on stderr** (validated).
3. Fail-open warning on an allowed prompt: **decided, status-line-only** (the plan's fallback): `block`, `warn` and `stdout` modes were not tested and the retest was declined, so the hook stays silent on allow and the status line shows `GUARDRAIL OFF: <reason>` (also for `UNKNOWN`). No reliance on `systemMessage` or stdout. Whether the typed text survives a refusal is unknown; the continuation line is in the banner message either way.
4. Snapshot staleness after long idle is normal; first prompt after a long break fails open with a warning.

## 5. Retest

Offered and declined (2026-12-14). Decision: use the status-line-only warning (point 3 above). The untested modes stay untested; revisit only if the status-line warning proves too easy to miss in the week-one review.

## 6. Clean-up status

Done 2026-12-14: `/tmp/048-spike/` removed (including the stray `mode,` file), the temporary `statusLine` and `UserPromptSubmit` entries removed from `.claude/settings.local.json` (original restored byte-for-byte), throwaway scripts and backup removed from the scratchpad. Confirmed with `ls` (nothing left) and `git status` (clean apart from this file and `tasks.md`).

## 7. T013 manual check (2026-12-14)

- Subscription line compared with `/usage` in the same session: the 5-hour and weekly percentages and both reset times match (5-hour 55% vs 57% a moment later, i.e. refresh timing only; weekly equal; reset times equal, shown as weekday + time vs date + 12-hour clock).
- Files: `.claude/budget.json` and the snapshot are mode 0600, all `.claude/logs/*` and `budget.json` are gitignored, log lines carry no token or prompt text.
- **Two defects found in the real log, both caused by several sessions refreshing at the same moment**, fixed with regression tests before T014: (1) two `config_created` lines (check-then-create race) and (2) one DeepSeek `session_start` logged twice (the shared "sessions seen" file was rewritten in full by each session, so a concurrent write dropped an id). Both now use atomic exclusive creation (`O_EXCL`): `budget.json`, and one marker file per session under `.claude/logs/sessions/` (pruned after 14 days). The obsolete `sessions_seen.json` is deleted. The current `builder_usage.jsonl` still holds those duplicate lines from before the fix (the week-one summary should be read with that in mind, or the file cleared before the measurement week).

## 8. T017 manual SC-005 run (2026-12-14)

Reported by Jean Claude: it works (threshold set below current weekly usage → next prompt refused with the banner; raised again → accepted at once; the DeepSeek terminal unaffected). Free-text details of the banner and of the input box after a refusal were not itemised.

