# Quickstart: validating 054

Prerequisites: staging built from the latest prod backup on the exact SHA, LinkedIn switched off before any probe, `cv_prepare_enabled` on, master CV imported on staging (as in the 052 rehearsal), a CV identity imported on staging (a synthetic one is fine; the real one only if the PO runs the import), `cv-runner` up.

1. **Spike (before product code)**: build the `cv` image target with the generic harness; render the synthetic CV fixture (synthetic identity and photo) in the container and on the Mac. Pass criteria are research R11 (page count, Carlito, photo, page-1 diff, size). Pass = GO for Option A; any miss = NO-GO and Option B is re-planned. The PO decides at this stop.
2. **Unit/contract (CI)**: `python -m pytest tests/` (storage state machine, one active run per job under concurrency, API scopes/409/422, decision parity CLI vs app, sentinel test, `claim_next_task(types=…)`), `ruff check .`, web lint/typecheck/vitest, OpenAPI snapshot and generated types in sync.
3. **Happy path (staging, real LLM, `CV_PUBLISH=off`)**: on a job with title and company, Prepare with a direction; no stop before the CV; the run reaches `awaiting_approval`; the page images are readable page by page on a phone and Download returns the exact PDF; What changed lists master version, kept/left roles, written title and profile, contact profile, not claimed.
4. **Stop and fix**: a job without a company stops with only the Company field; Continue resumes; Stop leaves the job in To prepare (status unchanged, not archived).
5. **Revise**: reject with one note; a new version appears; both versions open; only one approved.
6. **Approve and download**: Approve; job is `ready`; Download PDF equals the stored sha256 (and the published Nextcloud file on prod).
7. **Two devices**: decide on both; the second gets "Already decided".
8. **Failure**: stop the `cv-runner` container: the run shows "CV service not running"; start it: the run proceeds. Delete the identity photo in staging (or run with no identity): the run fails at start with a plain message.
9. **Leak check**: grep the staging API and runner logs and `task_events` for the sentinel used in the test master: zero hits.
10. **A11y**: Lighthouse accessibility 100 on the new screens, light/dark, mobile/desktop.
11. **Prod (PO steps, agents never write prod DB without a go)**: on the Mac, run the generic-harness parity check (document.xml hashes, PASS/FAIL); build the identity pack locally (`python -m scripts.cv_identity pack …`) and pipe it over ssh into the api container (`import -`), never copying a file to verva; read-only check `python -m scripts.cv_identity show` (version, sizes, hashes only); master imported (spec 052); deploy; one real application from the phone; FELFEL/Lausanne known case; nightly cron and tracker smoke unchanged.
12. **Repo guard**: `python -m pytest tests/test_no_personal_strings.py` green in CI; on the Mac with the local literal-strings file present it is green too.
