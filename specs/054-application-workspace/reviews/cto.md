# cto — 054 plan review (`1150880`), 2026-12-16: **APPROVED with conditions; P1–P3 need the PO before `/speckit-tasks`**

Read: `plan.md` (summary, constitution check, design decisions, structure, open points), `research.md` R1 and the security/failure notes, the open-point table.

The design is sound. Running one graph **segment per task** (start → next stop → exit, state in the checkpointer) is the right answer to the pipeline lock and to runs that wait days at a gate. Answering gate 1 with a pure function, never sending `abort` from Stop (it would archive the job), a thread id per run, idempotent decisions (`gate_seq`), control-line-only events with a sentinel test, the fail-loud photo/harness check, and a server flag for rollback all hold up. Option A (verva) is right for "Prepare from the phone"; the spike as GO/NO-GO is the right first task.

## PO decisions

### P1 — The GitHub repo is public (security, outside 054 but found by it)
- The plan protects new personal data (harness, photo) by keeping it out of git. Good, but the finding raises a wider question: what is already public? Specs, reviews and docs name the tailnet host, ports, the Tailscale login, the server layout, job targets and companies applied to. None is a secret, but together they map your infrastructure and job search for anyone.
- Given your security constraint, I recommend **making the repo private** (one click on GitHub; CI keeps working). If you want it public as a portfolio piece, then a scrub first: gitleaks over the full history plus a grep for personal strings, and a policy that infra names stay out of committed docs.
- Either way, keep the plan's test that guards the repo against your contact strings.

### P2 — PDF preview (OP4)
- **A, bundled pdf.js** (plan's choice): real PDF, text selectable, zoom. A new web dependency (~1 MB with its worker). If chosen: pin `pdfjs-dist` ≥ 4.2.67 (fix for CVE-2024-4367), `isEvalSupported: false`, self-hosted worker, no CDN.
- **B, page images rendered on the server** (`pdftoppm` in the `cv` image, PNG per page at 2×, cached per version): no new web code, fast on the phone, nothing parses PDF in the browser. It is still the PDF itself, page by page, and Download gives the exact file.
- My lean: **B** (smaller attack surface and less front code for a few applications a month). A is also acceptable with the conditions above. PO's call.

### P3 — FR-003 wording (OP9)
- Agree with A: a run started in the app is answered from the CLI through `docker compose exec cv-runner`. The Mac CLI keeps working for runs started on the Mac. Amend the spec.

## Conditions (fold into tasks; no re-review)

- **C1 — Harden the `cv-runner` container.** It holds DB access and runs Node and LibreOffice next to the volume: non-root user, read-only root filesystem with a tmpfs for LibreOffice's profile and temp files, no extra capabilities, memory limit. Test the compose file for these keys.
- **C2 — Environment allow-list is explicit and tested.** The subprocess gets only the LLM settings, `CV_*`, `JOB_AGENT_API_URL` and the agent token. A test runs the driver with a fake `.env` holding a sentinel secret and asserts the subprocess cannot see it.
- **C3 — Spike pass criteria written before running it.** Same page count as the Mac PDF for the fixture, Carlito embedded (no fallback font), photo present, visual diff of page 1 under an agreed threshold, image size measured against OP12. A miss on any is NO-GO, and Option B is re-planned.
- **C4 — Provisioning is a PO step with a checklist.** `/opt/cv-pipeline` (harness) and the photo on verva are created by the PO, outside git, owner-only permissions; quickstart lists the exact commands and a read-only check. The master stays in the DB (spec 052); no master file goes to verva.
- **C5 — Backups and retention.** The deploy backup includes the checkpointer DB, `cv_outputs/` and `cv_versions/` (keep it as a task with a test). The checkpointer holds CV and job-ad text: same protection as the DB, never in logs. State the retention (versions kept indefinitely is fine at this volume).
- **C6 — Deploy uses the fixed order.** New tables go through `SCHEMA` and the drift audit (049, deploy fix `f27d602`); staging from the newest prod backup with LinkedIn off before any probe.
- **C7 — Prerequisite guard.** The runner forces `CV_MASTER_SOURCE=api`: it fails at start with a plain message if no master exists (the prod master is imported as version 1, so this is a guard, not a blocker).

## Open points

| # | cto view |
|---|---|
| OP1 where it runs | A, agreed; spike decides |
| OP2 topology | A, agreed with C1/C2 |
| OP3 harness provisioning | A, agreed with C4 |
| OP4 PDF preview | **PO** (P2); lean B |
| OP5 polling 3 s | A, agreed |
| OP6 Stop semantics | A, agreed |
| OP7 `cv_prepare_enabled` | A, agreed |
| OP8 contact-flag stop timing | A, agreed |
| OP9 FR-003 | **PO** (P3); A |
| OP10 Nextcloud each render | A, agreed |
| OP11 no revision cap | A, agreed |
| OP12 image size | A, agreed; measured in the spike (C3) |

## PO answers (2026-12-16)
- P1: **keep the repo public** ("my LinkedIn profile is public anyway"). Personal data moves to the DB instead of files: contact profiles and photo become user-space data served by the API; the render harness becomes generic and is committed. This replaces the `/opt/cv-pipeline` host mount (C4 now: no personal data on disk outside the DB/volume). The repo guard test against personal strings stays.
- P2: **B**, page images rendered on the server (`pdftoppm`, PNG per page, cached per version); no pdf.js.
- P3: **A**, amend FR-003 (CLI answers app runs via `docker compose exec cv-runner`).

## Revision notes addition (revision-notes-plan.md, a2307a1), 2026-12-16: **APPROVED with conditions**
cto agrees with the four recommendations (edit select/nodes/lint additively, LLM fallback for classification only, reorder with the current role first, ship in 054); PO go pending. Conditions:
- R1 Parity: without overrides, `select_cv` output and the rendered data are byte-identical to today (fixture test); the T008/T057 pins on `select.py`/`lint.py` are updated deliberately in the same commit, with the reason.
- R2 Facts only: an include/move intent can only target items that exist in the master; nothing is ever added that the master doesn't hold. The LLM fallback returns a value from the fixed intent list plus the PO's own target words, validated against a schema; it never writes CV text.
- R3 Overrides live on the run only, never written to the master CV.
- R4 Length: "one line" / "N lines" maps to an explicit character limit stated in the plan; the new lint check enforces it with one retry; if still over, the note is reported "not applied" with the reason.
- R5 Em dash leak: two revisions put an em dash in the profile. The lint `em_dash` check plus retry must catch LLM text before render; find why it didn't, test it, and never ship a version with an em dash in LLM-written text.
- R6 Nothing silent includes reviewer-raised notes: every open note, the PO's or the reviewer's, is shown with its status.

## Next
PO answers P1–P3 → spec FR-003 amended → `/speckit-tasks` with C1–C7 folded in (spike first, stop at its GO/NO-GO) → evals gate.

## PO amendment to C1 (2026-12-16, after the spike)

The `job_data` volume is root-owned, so a non-root runner cannot write the DB. **C1 amended**: `cv-runner` runs as **root** with `cap_drop: [ALL]`, `security_opt: no-new-privileges:true`, `read_only: true` root filesystem, `tmpfs` for `/tmp` and the LibreOffice profile, a `mem_limit`, and **no ports**. Root without capabilities cannot override file permissions, so it reaches only what its own uid owns (the volume). No volume ownership change on prod.
