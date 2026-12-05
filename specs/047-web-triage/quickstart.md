# Quickstart — Web triage (047)

Validation scenarios to prove the feature end-to-end. Runs against staging (`:10000`), never prod, unless the release flow says otherwise.

## Prerequisites

- Staging up: `scripts/staging.sh up <sha>` (enables `web_front_enabled` on the staging copy).
- Enable the actions flag on staging: `web_actions_enabled = on` in the staging DB (or via `docker exec`).
- API base `https://verva.taild1340b.ts.net:10000/api`; identity = the Mac's Tailscale login.

## 1. Next-statuses (D1 / FR-005)

```bash
curl '…/api/v1/me/jobs/<new-job-id>/next-statuses'
# expect allowed = queued (To prepare), applied, archived — no rejected/offer.
curl '…/api/v1/me/jobs/<archived-job-id>/next-statuses'
# expect allowed = new only.
```

## 2. Archive → Undo leaves no history (D4 / FR-004, SC-004)

```bash
curl -X PUT '…/api/v1/me/jobs/<id>/status' -d '{"status":"archived","notes":"<reason>"}'
# capture .undo.history_id
curl -X POST '…/api/v1/me/jobs/<id>/undo' -d '{"history_id":<id>}'
# then the job is back to `new`, and status_history for that job shows no archived row.
```

## 3. Note-only save adds no history (D2 / FR-009)

```bash
curl -X PUT '…/api/v1/me/jobs/<id>/note' -d '{"note":"referred by X"}'
# status unchanged, status_history unchanged.
```

## 4. Multi-status + facets (D3/D6/D7, FR-017–FR-022)

```bash
curl '…/api/v1/me/feed?status=queued&status=ready&work_mode=remote&posted_within=14'
# every item is queued/ready, remote, posted within 14d; total is exact.
curl '…/api/v1/me/feed/facets'
# work_mode has remote/hybrid/on-site/unknown with counts.
```

## 5. Parity + FELFEL/Lausanne still green (SC-006)

```bash
python -m scripts.fingerprint --db <db> --as-of <date> --out /tmp/a.json
python -m scripts.fingerprint --db <db> --as-of <date> --out /tmp/b.json
python -m scripts.compare_fingerprints /tmp/a.json /tmp/b.json   # no diff
```

## 6. Accessibility (SC-005)

Run the R0 Lighthouse pass on the new screens (job action bar, filter sheet, Applications, date sheet, archive picker) — light/dark, mobile/desktop — expecting zero failing audits.
