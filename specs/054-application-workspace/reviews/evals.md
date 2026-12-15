# evals — 054 gate (`14b7b27`), 2026-12-16: **PASS with four additions (A1–A4) to apply before `/speckit-implement`; no re-gate**

Checked: spec FRs and SCs, cto conditions C1–C7 and the PO answers P1–P3 against `tasks.md` (63 tasks); stops; the 051/052 lessons.

What holds:
- Spike first with criteria committed before anything runs (T002), STOP at T007; nothing else starts without the PO's GO.
- P1 applied cleanly: identity (contact blocks, photo) is a user-space record served by the API, separate from the append-only master (right call: no photo copied into every master version, 052's byte-exact export untouched); generic harness committed under `render/`; guard test by pattern plus an optional gitignored literal list that never prints the string.
- P2: page images by the runner, never in a handler; exact PDF on download (SC-002 test with sha256/ETag). P3: FR-003 amended.
- C1 compose hardening tested key by key (T024); C2 env allow-list with a sentinel-secret test (T029); C5 backups include checkpointer and version dirs, page cache excluded (T025); C6 `SCHEMA` + drift order; C7 master/identity guards.
- Gate 1: pure `decide_analysis`, CLI built through the same function (no drift), Stop never produces `abort` (T022/T023). Driver prints control lines only; sentinel test across prepare, failure and resume (T031).
- One active run per job under concurrency, `gate_seq`, immutable versions, one approved version (T020).
- Staging from the newest prod backup with LinkedIn off before any probe, now that LinkedIn is on in prod (T036, T060).

## A1 — Deploy needs its own go
T062 runs `deploy.sh` right after the merge. The rule is "no deploy without the PO's go", and merge approval (T061) is not that go. Split T062: merge and tear down staging, then **STOP with the deploy plan** (backup, order, verification, rollback), then deploy on the PO's go.

## A2 — The Mac CLI must keep working across the switch
T017 makes the renderer use `<repo>/render` and read identity from the API. After merge, a CLI run on the Mac fails until the identity is imported on prod. Make the order explicit and safe:
- The renderer falls back to the old behaviour only when `HARNESS_DIR` points at the legacy harness (documented rollback), otherwise fails loud with "Import your CV identity".
- `docs/cv-identity.md` and T063 put the identity import **before** any Mac CLI or app run after the deploy, and the Mac harness parity check before the import.
- A test: with no identity on the API and the default harness, the CLI stops at start with that message and writes nothing.

## A3 — The spike must measure the image verva will run
verva is amd64; a Docker build on the Mac is arm64 by default, and LibreOffice/font rasterisation can differ by architecture. T006/T007: build the `cv` target with `--platform linux/amd64` (or the throw-away build on verva), and report the platform with the numbers. The Mac reference render uses the same generic harness and fixture.

## A4 — Record which identity a version used
Versions record the master version (spec 052); add `identity_version` to `application_versions` the same way, so a CV can be traced to the contact details it carried (T020/T029 tests, data-model.md).

## Next
Apply A1–A4 to `tasks.md` and `data-model.md`, commit, then `/speckit-implement` from T001; stop at T007 (spike GO/NO-GO).
