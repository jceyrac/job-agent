# Quickstart: validating 054

Prerequisites: staging built from the latest prod backup on the exact SHA, LinkedIn switched off before any probe, `cv_prepare_enabled` on, master CV imported on staging (as in the 052 rehearsal), the harness directory and photo provisioned on staging (synthetic stand-ins in CI, the real ones on staging/prod by the PO), `cv-runner` up.

1. **Spike (before any code)**: build the `cv` image target; render the synthetic CV fixture inside the container; PDF fonts are Carlito, page count equals the Mac output for the same fixture; record image size and build time. Pass = GO for Option A.
2. **Unit/contract (CI)**: `python -m pytest tests/` (storage state machine, one active run per job under concurrency, API scopes/409/422, decision parity CLI vs app, sentinel test, `claim_next_task(types=…)`), `ruff check .`, web lint/typecheck/vitest, OpenAPI snapshot and generated types in sync.
3. **Happy path (staging, real LLM, `CV_PUBLISH=off`)**: on a job with title and company, Prepare with a direction; no stop before the CV; the run reaches `awaiting_approval`; the PDF is visible page by page on a phone; What changed lists master version, kept/left roles, written title and profile, contact profile, not claimed.
4. **Stop and fix**: a job without a company stops with only the Company field; Continue resumes; Stop leaves the job in To prepare (status unchanged, not archived).
5. **Revise**: reject with one note; a new version appears; both versions open; only one approved.
6. **Approve and download**: Approve; job is `ready`; Download PDF equals the stored sha256 (and the published Nextcloud file on prod).
7. **Two devices**: decide on both; the second gets "Already decided".
8. **Failure**: stop the `cv-runner` container: the run shows "CV service not running"; start it: the run proceeds. Remove the photo file: the run fails at start with a plain message.
9. **Leak check**: grep the staging API and runner logs and `task_events` for the sentinel used in the test master: zero hits.
10. **A11y**: Lighthouse accessibility 100 on the new screens, light/dark, mobile/desktop.
11. **Prod (PO steps, agents never write prod DB without a go)**: provision `/opt/cv-pipeline` and the photo; master imported; deploy; one real application from the phone; FELFEL/Lausanne known case; nightly cron and tracker smoke unchanged.
