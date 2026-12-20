# Quickstart: validating 057

Prerequisites: staging built from the newest prod backup on the exact SHA; LinkedIn is **off** on staging except during step 5, which needs the PO's explicit go.

1. **Unit and contract (CI)**: `ruff check .`; `python -m pytest tests/` (retry, pacing, one page per call, budget, no cooldown, report format, request budget, timeout guards, direct-vs-API identity); web lint, typecheck, vitest, build; `npm run check:api` shows no drift.
2. **Search list**: the test asserts 29 calls, `results_wanted=10`, `offset=10` on exactly the four Switzerland page-2 calls.
3. **Cooldown gone**: with a stubbed refusal storm the run ends `stopped_429`; the next day's schedule says run; a leftover `cooldown=pending` in a copy of the config is ignored.
4. **Timeouts (FR-008)**: `TASK_TIMEOUTS["scrape"] == 7200`; the guard test ties it to `LINKEDIN_BUDGET_SECONDS + 3600`; `bash -n scripts/deploy.sh scripts/staging.sh` unchanged.
5. **Staging probe (PO go required)**: run `python -m scripts.linkedin_probe --staging` in the staging container (it builds the scraper directly, writes nothing, and leaves the staging LinkedIn switch off) (3 searches, 5 descriptions, per-request log of kind, status, retry number and pause); expected: no traceback, the stored source-run line shows `requests`, `refusals`, `retries`, `pause_seconds`, `descriptions_capped`, at most 8 refusals; report counts and PASS/FAIL only.
6. **After release (PO's switch)**: for 7 daily runs read the source-run lines: runs completing 29 searches (SC-001 target at least 6 of 7), refusals/requests at most 20% (SC-002), LinkedIn duration at most 45 min after the backlog (SC-003). Agents report; read-only.
