# CV identity behind the API (spec 054) — runbook

The CV owner's **contact details** (name, email, links, the Swiss and French contact blocks) and **photo** are personal data. The GitHub repository is public, so they live in the **database** (user space, table `cv_identity`), not in git and not in a file on the server. The CV agent reads them from the API at render time; the render harness (`render/`) is generic and committed.

**Rules.** Scripts and logs print only versions, sizes, hashes and PASS/FAIL, never a value. **No personal data on disk outside the database and the data volume.** Never copy the identity or the photo to verva as a file: the pack is built on the Mac and piped over ssh into the api container, so it stays in memory there.

## What moves where

| Before | After |
|---|---|
| Contact constants hard-coded in the Mac harness `~/AI-Suite/.cv_pipeline/render_cv.js` | `cv_identity.content` in the DB, served by `GET /v1/me/cv-identity` |
| The photo as a Mac file path in the master CV | `cv_identity.photo` (PNG, at most 1 MB), served by `GET /v1/me/cv-identity/photo` |
| The harness outside the repo | `render/` in the repo, generic, no personal string |
| A `/opt/cv-pipeline` host mount | dropped |

A test (`tests/test_no_personal_strings.py`) fails the build if a phone number, an email outside the allow-list or an absolute home path appears in `render/`, `core/cv_agent/` or the fixtures. You can add your own literal strings, one per line, to a gitignored `.personal_strings` file at the repo root; that test also checks them.

## Identity file format

`identity.json` (a local file, never committed):

```json
{
  "full_name": "...",
  "email": "...",
  "links": {"linkedin": "...", "site": "...", "github": "..."},
  "contacts": {
    "swiss":  {"location": "...", "phone": "...", "note": "..."},
    "french": {"location": "...", "phone": "...", "note": "..."}
  }
}
```

The photo is a PNG of at most 1 MB (optional). A synthetic example lives in `tests/fixtures/cv_identity/`.

## One-time import (run by the PO, from the Mac)

The import writes the live database. Agents never run it on prod; Claude Code rehearses it on staging only.

1. **Pack locally.** Validates the file and writes an owner-only (mode 0600) pack; prints sizes and hashes only:

   ```bash
   python -m scripts.cv_identity pack --identity ~/path/identity.json --photo ~/path/photo.png --out /tmp/identity-pack.json
   ```

2. **Backup first.** The import refuses unless a database backup younger than 1 hour exists (the same rule as the master import, see `docs/master-cv.md`).

3. **Import.** Pipe the pack over ssh into the api container (no `set -x`), then delete the local pack:

   ```bash
   ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.cv_identity import -' < /tmp/identity-pack.json && rm /tmp/identity-pack.json
   ```

   Expected: `backup ok`, then `PASS: stored version 1` with two sha256 values. On `FAIL` or `REFUSED` nothing was stored; the failure lists field paths, never values. A second import replaces the identity as version + 1.

4. **Check later, read-only:**

   ```bash
   ssh verva 'cd /opt/job-agent && docker compose exec -T api python -m scripts.cv_identity show'
   ```

## Order after the deploy (evals A2)

1. **Mac parity check**: render the same data with the legacy harness and with `render/` and compare (the harness parity script, see the spec's quickstart).
2. **Identity import** (above).
3. Only then any **Mac CLI** run (`python -m core.cv_agent.cli`) or any **app** run.

Until the identity is imported, the CLI **stops at start** with "Import your CV identity" and writes nothing (no output folder, no checkpoint, no status change), and the app's Prepare action reports the same prerequisite.

## Rollback for the Mac CLI

Point the CLI at the legacy harness: `HARNESS_DIR=~/AI-Suite/.cv_pipeline`. The legacy behaviour is used only when `HARNESS_DIR` explicitly names that directory; the default is the committed `render/`. `HARNESS_DIR` is separate from `CV_PIPELINE_DIR` (the master export).

## Mac harness parity check (T018; run by the PO)

Before the first Mac CLI or app run after the deploy, prove that the generic harness reproduces your old CV byte for byte (document text and image). It renders one real tailored data file with the old harness and with `render/` fed your identity from the API, and prints only hashes and PASS/FAIL:

```bash
(cd render && npm install)              # once
python -m scripts.dev.harness_parity --data ~/AI-Suite/job_agent/outputs/<Company - Title>/cv_data_<slug>.json
```

It needs `JOB_AGENT_API_URL` and a `read:me` token (as the CLI), the identity imported, and `npm install` done in the legacy directory too. Work files live in a private temp directory removed at the end. On `FAIL` do not run the app against prod: send the two hashes.
