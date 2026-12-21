# 058 staging rehearsal (T029), 2026-12-21

- Staging on exact SHA `cb27b295edb15ff61854c4f75ba1359df5238599` (`/api/health` reports it), built from the newest prod backup, LinkedIn switch `false`. CI: `tests` green on this SHA; `web` last ran green on `3aad0e1` (web/ and api/ identical, path-filtered workflow).
- Storage init: the two `interactions` columns and the two batch tables exist. Drift audit: "ok — no schema drift".
- E1 (storage level, in the staging worker container, staging DB only): 12 applied jobs, batch "No reply" with the default date and two per-row dates. 12 updated, 0 skipped, all 12 rejected, both per-row dates stored. Undo: 12 restored, 0 skipped, 0 jobs differ from their pre-batch state (tracking row, status history, events). A second Undo is refused ("already undone"). Counts only; no job content recorded.
- Web 200, tracking endpoint answers like the feed for tailnet callers (153 tracked "applied" rows, expected fields present), 0 tracebacks in the staging API log.
- Not yet done: the PO's phone/desktop check and E2 timing (T030).

## Re-deploy after the PO's E2 feedback (2026-12-21)

- Staging rebuilt on `5f67f6a5d711fcffc5a5c1b110484bb2b0bdf0c2` (CI green on both workflows for this SHA), fresh copy of the newest prod backup, LinkedIn off; `/api/health` reports the SHA; drift audit "no drift".
- Checked on one staging job set to `ready`: Interview invite without an application date is refused with "This job is not applied yet. Say when you applied first."; with an application date after the event date it is refused, nothing written (still `ready`, 0 events); with an application date before it, Applied and the event are recorded together and the status is `interviewing`.
