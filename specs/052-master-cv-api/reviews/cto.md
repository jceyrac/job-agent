# cto — 052 plan review, 2026-12-14: **APPROVED with conditions; B1 needs the PO's decision before `/speckit-tasks`**

Read: `plan.md`, `research.md`, `data-model.md`, `contracts/master-cv-api.md`; checked `core/cv_agent/lint.py::_iter_text`, the `Dockerfile` (`COPY . .`, so `scripts/` is in the api image) and the compose `api` service.

The design is sound: one source served by the API (the file lives only on the Mac, R2 is right), append-only versions with `BEGIN IMMEDIATE` compare-and-insert, a pure `to_legacy`/`from_legacy` pair so selection and lint logic stay untouched and parity is provable, one pinned version per run, the switch on the agent side, content kept out of logs and 422 bodies. The 051 lessons (types with the snapshot, staging from the latest backup) are built in.

## B1 — blocking, PO decision: the em dash change puts em dashes into CVs

- The PO's standing CV rule: **em dashes are removed from all CV prose** (an AI-generation tell); en dashes in date ranges are fine.
- The plan's R1 drops the save check **and** exempts exact master strings in `_check_em_dash`. Net effect: an em dash typed into the master prints in every CV that uses that line, with no warning anywhere.
- Options:
  - **A (recommended): keep the em dash check on save, lint unchanged.** The master stays clean at the source, the lint keeps guarding the LLM text, no lint change. The boards get the red field error back.
  - **D: no blocking check, a non-blocking warning on save** ("This line has an em dash; it will appear in your CVs"), plus the lint exemption from R1. Freedom with the consequence visible.
  - C (the plan as written): no check, lint exemption, no warning. Not recommended: it silently breaks the rule.
- Whichever is chosen, record it in the spec's clarifications and FR-005.

## Conditions (fold into tasks; no re-review)

- **S1 — The migration is a prod write, run by the PO.** Agents never write the live DB. The script must: refuse if the user already has any version (no second v1); take or require a fresh backup first; run as `docker compose exec -T api python -m scripts.master_cv import - < cv_data_master.json` (no `set -x`, nothing echoed); print counts, hashes and PASS/FAIL only. The quickstart gives the PO the exact command; Claude Code rehearses it on staging only.
- **S2 — First switch to `api` mode with no sidecar.** Define it: if `cv_data_master.json.version` is missing, compare the file's hash with the API's current `export_sha256`. Equal → write the sidecar and continue. Different → stop ("the file changed since the migration"). Test both.
- **S3 — Import warnings are reported.** In import mode, print the count per validation rule that the legacy master would fail on save, so the PO knows before the first edit that a save will be refused for an unrelated field. Today's master should report 0; the test asserts the report shape.
- **S4 — No-op versus conflict order.** A save whose content equals the current version returns 200 with no new row, even if `based_on` is stale. Anything else with a stale `based_on` is a 409. State it in the contract and test both.
- **S5 — `master_version` survives other application writes.** Status or notes updates from the web omit the field; add a test that they never null it.
- **S6 — Conflict UX.** After a 409 the edited text must stay visible (and copyable) under the banner; "Reload latest version" must not throw it away without a confirm. Add to the web component test.
- **S7 — Authors.** `cli` means `scripts/master_cv.py` running in the container, not a token: the agent token stays `read:me` only, and no new `write:me` token is created for this spec. Say it in the contract.

## Open points

| # | cto view |
|---|---|
| OP1 DB table | A, agreed |
| OP2 whole-document PUT | A, agreed |
| OP3 env switch | A, agreed |
| OP4 import over stdin in the api container | A, agreed, run by the PO (S1) |
| OP5 `spaced_dash` on save | A, agreed; same reasoning as B1-A. **PO to confirm** |
| OP6 `Present` in dates | **PO**. Allow it only if he uses it; cheap either way |
| OP7 deterministic ids at migration | A, agreed (position in the seed keeps duplicates distinct) |
| OP8 default flip to `api` | A, agreed, flipped by the PO after one clean prod application |
| OP9 no back-fill | A, agreed |

## PO answers (2026-12-14)

- B1 → **A**: em dash refused on save; `lint.py` unchanged (drop R1's lint exemption and its test).
- OP5 → **A**: spaced dash refused on save.
- OP6 → allow `Mon YYYY – Present`.
- Spec FR-005, clarifications and `mockups/README.md` updated.

## Next

PO answers B1, OP5, OP6 → spec clarifications updated → `/speckit-tasks` with S1–S7 folded in → evals gate.
