# cto review — 051 plan (`6cd6628`), 2026-12-14: **APPROVED with conditions → `/speckit-tasks`**

Based on the plan summary and the root-cause timeline (R11): the 1.3.0 → 1.5.0 jump on 2026-12-04 through the unpinned requirement, on top of a request volume that was already at LinkedIn's limit. The fix targets both: far less volume, and the retry the old version had.

## Decisions on the open points
- **O1** private `_fetch_details`: OK, behind the spike task, with jobspy pinned (1.5.0) and a test that fails loudly if the private function's signature changes on an upgrade.
- **O2** 403 + 429 + the "blocked" signal count as refusals: OK.
- **O3** "first run that reaches LinkedIn": OK. With the move to one run a day it mostly matters for manual runs.
- **O4** drop a posting whose description fetch failed, retry next day: OK.
- **O5/O6/O7/O9/O10**: as recommended (one-liner reset, manual runs obey the schedule, timeout = refusal, proxy = new spec, traceback logging only).
- **O11** one retry after 20–40 s, stop on a second consecutive refusal: OK. **Add the per-run cap of 3 retries** as the safety net for alternating refusals. Restarting a listing search at page 1 on retry is acceptable (≤ 2 extra pages).
- The spec edits that align FR-004, US2, SC-001/SC-005 and the edge case with O11 are accepted: the PO approved the retry rule on 2026-12-14.

## Conditions
- **C1 — End-to-end test of the description path (lesson from today's 050 bug).** `_posting_payload` drops `description_md`, so with `ingest_via_api` on no job got it, and no test caught it because each half was tested separately. For 051: one test from a JobSpy fixture (listing-only + selective description fetch) through the orchestrator's real payload → `POST /v1/ingest/batch` → DB, asserting `description`, `description_md`, `last_seen` for known jobs, and that known jobs are sent without a description fetch. Do 051 after the 050 payload fix lands, and rebase on it.
- **C2 — Request budget is asserted, not just documented.** A test counts the HTTP calls of a simulated run (25 searches, N unknown jobs) and fails above 54 listing + N description + 3 retries.
- **C3 — The schedule switches to once a day separately (crontab), before 051 ships.** The in-code "once a day" gate stays as protection for manual runs.
- **C4 — Re-enabling LinkedIn is the PO's action**, after the release is verified, with the catch-up run watched (≤ 54 listing + 150 descriptions).

**Next:** `/speckit-tasks`, then the evals gate.
