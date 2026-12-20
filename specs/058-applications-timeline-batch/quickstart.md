# Quickstart — validating spec 058

Prerequisites: CI green on the exact SHA (both workflows: web changes); staging built from the newest prod backup on that SHA with LinkedIn switched off; synthetic jobs only for any write test.

1. **Unit and contract (CI)**: `ruff check .`; `python -m pytest tests/` (events with interview type/round, `checked`, delete recompute, tracking filters and sort, batch mapping, skips, per-job atomicity, undo exactness for 20 jobs, window, scopes, isolation); web typecheck, lint, vitest, build; `npm run check:api` no drift; OpenAPI snapshot.
2. **Migration**: on a copy of the prod backup, storage init adds the two columns and the two tables; a second run changes nothing; `scripts/schema_drift_audit.py` reports no drift; existing events keep NULL type/round.
3. **Timeline (staging, phone width)**: on an applied test job add an interview dated last Tuesday (video, round 1), change the Applied date, delete a wrong event (confirmation shown), reload; order by date, status follows the latest status-bearing event, no date prefilled.
4. **Filters**: with 6 synthetic open applications, "Applied: last month" + "No news 30 d+" shows exactly the matching ones; chips remove; the Filter button shows the count; "Show N" matches.
5. **Batch**: select 3, outcome No reply 30 Nov with one row overridden to 15 Nov, update: each job rejected with reason "No reply", rows stay with a check; Undo restores all three exactly (status, notes, events); a row whose status does not allow the outcome is skipped with its reason.
6. **Desktop (1280 wide)**: same flow as a table with a side panel.
7. **Isolation and scopes**: a token without `write:me` gets 403 on batch and undo; another user's job id is skipped as not found.
8. **After release (PO)**: the first month-end routine under 5 minutes on desktop (SC-001); the PO reports whether Streamlit is still needed (SC-003). Agents do not write prod.
