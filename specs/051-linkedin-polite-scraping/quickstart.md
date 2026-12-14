# Quickstart: validating LinkedIn polite scraping

## A. Before release (no network, on the dev Mac)

```bash
pip install -e ".[dev]"
python -m pytest tests/test_linkedin_polite.py tests/test_ingest_linkedin_state.py \
  tests/test_scraper_purity.py tests/test_api_ingest.py tests/test_api_guard.py \
  tests/test_api_openapi.py tests/test_ingest_identity.py
ruff check . && python -m pytest tests/
```

Expect: all green. Spot checks inside the tests: 25 distinct pairs; every recorded pause in range; zero LinkedIn calls after the first simulated 429; description fetches only for ids absent from `known_urls`; direct and API paths write the same state.

## B. Staging (exact SHA, LinkedIn off)

`scripts/staging.sh up <full-sha>` with `scraper.linkedin.enabled=false` on staging. Expect: `GET /v1/ingest/plan` includes `known_urls` and `source_schedule`; a staging pipeline run logs `⚠️ [LinkedIn] disabled — skipped`; no LinkedIn request leaves staging.

## C. After deploy, still disabled

`./scripts/deploy.sh`; `tailscale serve status` lists `tcp 8501` and `https 8443 /api`; `git -C /opt/job-agent rev-parse HEAD` equals the merged SHA; health check OK; the next nightly run completes with LinkedIn skipped.

## D. PO re-enable runbook (Jean Claude decides when)

1. Flip the switch with the one-line `set_config('scraper.linkedin.enabled','true')` in `docs/linkedin-polite-scraping.md` (not `scripts/scraper_toggle.py all-on`, which enables every source).
2. The next pipeline run does the catch-up (≤ 54 listing + ≤ 150 descriptions, about 20 minutes). Watch `/var/log/job-agent/agent.log`: expect `Fetching from LinkedIn...`, 25 `[LinkedIn] '<term>' [<country>]` lines, pauses, and one `source_run` outcome line.
3. Read the state: `scraper.linkedin.last_run_date` is today, `scraper.linkedin.cooldown` absent, `scraper.linkedin.last_outcome` reads `completed …`.
4. The two later runs the same day log `⚠️ [LinkedIn] skipped — already ran today`.
5. If a refusal occurs: the log says `stopped at search N`, `cooldown` is `pending`, the next daily run logs `skipped — cooling down`, the one after runs normally.
6. Daily for 14 days: count new LinkedIn jobs per day (SC-002) and refusals in the log (SC-001).

Reset (only if the PO wants to retry the same day): delete `scraper.linkedin.last_run_date` and `scraper.linkedin.cooldown` with `JobStorage.set_config`; document, not a feature.

## E. Rollback

Set `scraper.linkedin.enabled` to `false` (immediate), or redeploy the previous SHA (the new plan fields are ignored by the old code and the `config` keys are harmless).
