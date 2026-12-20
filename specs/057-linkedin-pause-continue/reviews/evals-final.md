# evals — 057 post-implementation gate (T019), 2026-12-20

**Reviewer**: evals (Claude, orchestrator chat) · **Branch head**: `fe5381a`
**Verdict**: **PASS** — proceed to T020 (CI on both workflows for the exact SHA) and T021 (staging). Two notes, no blocker.

## Checked against the code

- Constants in `core/scrapers/boards/linkedin.py` match the spec and the PO's confirmed defaults: one page per call (`RESULTS_PER_CALL = 10`), pauses `(35,55)` / `(15,30)` / `(60,120)`, `MAX_RETRIES_PER_REQUEST = 3`, `MAX_REFUSALS_PER_RUN = 8`, `MAX_DESCRIPTIONS_PER_RUN = 60`, `LINKEDIN_BUDGET_SECONDS = 3300`.
- No environment read in the scraper (C2); the old `MAX_RETRIES_PER_RUN` name is gone from the code base.
- `TASK_TIMEOUTS["scrape"]` is 7200 s, tied to the budget by a test (FR-008).
- Probe runner `scripts/linkedin_probe.py` refuses without `--staging`, builds the scraper with `probe=True`, reads known URLs read-only, writes nothing; nothing in compose, staging, deploy or the orchestrator sets the probe (tested).
- CTO C1–C5 and evals E1–E3 are folded into plan, research, quickstart and tasks. Spec FR-005 wording aligned with C1 by the reviewer (no title ordering).
- Local: ruff clean, 1534 passed / 9 skipped; web typecheck, lint, 227 vitest, build green; `lint.py`, `graph.py`, `select.py` unchanged.

## Notes

- **N1 Probe on staging only by convention.** `--staging` is a self-declared flag: run on prod it would still write nothing, only send up to ~8 LinkedIn requests. Acceptable; T022 runs it only inside the staging container and only on the PO's go. The change from the plan (staging LinkedIn switch stays off, the runner builds the scraper directly) is accepted: it is safer.
- **N2 Watch (T025) is the real test.** Stubs prove the logic; only the 7 prod runs prove LinkedIn tolerates this pace daily. Keep E2's early alarm (2 stops in a row, or refusals above 20 % over 3 runs).

## Commit

Commit this file and the FR-005 wording fix in `spec.md` with T019 ticked.
