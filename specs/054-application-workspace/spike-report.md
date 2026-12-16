# Spike report (T007), 2026-12-16

Synthetic fixture only. Criteria: `spike-criteria.md` (committed before the run, commit `0f59cee`). Tool: `scripts/dev/cv_spike.py`. Build host: verva, throw-away image in a home directory, no prod volume, removed afterwards (verified: no image, no directory left).

**Platform: linux/amd64** for the container build and render (verva's architecture, native there). Reference render: Mac (arm64), generic harness, LibreOffice macOS.

| # | Criterion | Result | Verdict |
|---|---|---|---|
| 1 | Page count equals the Mac render | container 2, Mac 2 | PASS |
| 2 | Carlito embedded, no fallback font | Carlito-Regular, -Bold, -Italic only | PASS |
| 3 | Photo present in docx and in page 1 of the PDF | docx media part: yes; image on page 1: yes | PASS |
| 4 | Page 1 at 150 dpi: at most 1.0 % of pixels differ | **3.15 %** differ by more than 32 levels (4.04 % differ at all) | **FAIL** |
| 5 | Image size at most about 1 GB over the runtime image | cv 1.49 GB vs runtime 0.99 GB: **+0.50 GB** | PASS |

Overall by the pre-written rule: **NO-GO** (one miss). The PO decides.

## What the miss is (diagnostics, not criteria)

- Both renders: same page count, **same word sequence**, same line breaks, same page break (three roles on page 1).
- LibreOffice versions differ: container **26.8.3**, Mac **26.2.4**.
- The container render sits **about 4 px (0.68 mm at 150 dpi) lower in the top half** of the page (header block to the Languages heading) and is aligned in the lower half. Allowing a 1 px shift still leaves 1.31 %; after aligning each horizontal band to its best vertical shift, 1.68 % of the page still differs (anti-aliasing and hinting of the same glyphs). 27 % of the differing pixels are in the top 15 % of the page.
- Reading: the header block is a little taller in the newer LibreOffice. The pixel metric is dominated by that offset and by glyph rasterisation, not by a layout difference a reader would see.

## Other findings for the plan

- **Build**: cold build (`--no-cache`) **387 s** on verva. A normal commit rebuild is cheap after restructuring the Dockerfile (heavy layers before `COPY . .`): **13.7 s** warm. An earlier warm build in an intermediate run took 733 s; I did not keep its log and cannot explain it (likely host contention); not reproduced.
- **Dockerfile**: the `cv` stages sit before the final stage, so the default target is unchanged. The first draft put LibreOffice after `COPY . .` and would have rebuilt it on every commit; fixed.
- **C1 conflict (non-root vs the volume)**: the `job_data` volume files are owned by root. A non-root runner (uid 10001) cannot write `jobs.db` or its WAL, which the runner needs (heartbeat, run state). Options for T024: (a) root inside the container with `cap_drop: ALL`, read-only root filesystem, tmpfs, no-new-privileges and a memory limit (root without capabilities cannot override file permissions, but the volume stays root-owned); (b) change the volume ownership or group permissions on prod, which is a prod write and needs the PO's go. Recommendation: (a) for now, and say so in the compose-file test.
- Mac CLI and the runner will not produce pixel-identical PDFs (LibreOffice 26.2 vs 26.8); the PO's first real PDF check should be on the runner's output.

## Options for the PO

1. **GO with criterion 4 re-stated as a structural one** (same page count, same word sequence and line breaks, same page break, vertical offset at most 1 mm). Measured: all met (offset 0.68 mm). Recommended: the pixel rule compares two different LibreOffice versions, and after the switch the runner is the reference render, not the Mac.
2. **GO with the 1.0 % rule relaxed** (for example 4 %).
3. **NO-GO**, re-plan Option B (the Mac renders).

**PO decision (2026-12-16): GO**, with criterion 4 restated as a structural check, recorded in `spike-criteria.md` as a PO change after the result. Structural check measured: all met (page count, word sequence, line breaks, page break identical; vertical offset 0.68 mm). The container render is the reference from now on. LibreOffice is pinned in the `cv` target. C1 amended: the runner runs as root with every capability dropped (see `reviews/cto.md`).
