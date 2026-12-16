# Spike pass criteria (written before the run, task T002)

Committed before anything is built or rendered. Data: **synthetic** identity, photo and CV only (`tests/fixtures/cv_identity/`). Result format: numbers and PASS/FAIL, no content.

| # | Criterion | Pass when |
|---|---|---|
| 1 | Page count | The container render of the fixture has the same page count as the Mac render of the same fixture with the same generic harness |
| 2 | Fonts | Carlito (regular, bold, italic as used) is embedded in the container PDF and **no fallback font** appears in its font table |
| 3 | Photo | The photo is present in the `.docx` (a media part) and visible in page 1 of the PDF (an image on page 1) |
| 4 | Visual diff | Page 1 at 150 dpi, container vs Mac: at most **1.0 %** of pixels differ (default; the PO may change the threshold at the stop, the measured value is reported) |
| 5 | Image size and build | The `cv` target is at most about 1 GB larger than the current runtime image; build time recorded |

Platform (evals A3): the `cv` target is built and run as **`linux/amd64`** (verva's architecture), on the Mac under emulation or as a throw-away build on verva with no prod volumes. The report states the platform of both renders and of the build.

A miss on any criterion is **NO-GO**; Option B is then re-planned. The PO decides GO or NO-GO at T007.

## PO change after the result (2026-12-16)

The first run missed criterion 4 as written (3.15 % of page-1 pixels against 1.0 %); see `spike-report.md`. **The PO decided GO and restated criterion 4 as a structural check:**

> Criterion 4 (restated): the container render and the Mac render have the same page count, the same word sequence, the same line breaks, the same page break, and a vertical offset of at most 1 mm.

Reason: the pixel rule compared two different LibreOffice versions (container 26.8.3, Mac 26.2.4); the differences were a 0.68 mm header offset and glyph rasterisation, not layout a reader sees. From now on the **container render is the reference**, not the Mac. This change was made after seeing the result and is recorded as the PO's decision, not as a pass of the original criterion.

Measured against the restated criterion (same data as the run): page count 2 and 2 (pages of text 2 and 2); word sequence identical; line by line identical after whitespace collapse (47 and 25 lines on the two pages); page split identical; vertical offset 0.68 mm. **All met.** The side-by-side page 1 is `spike-page1-mac-vs-container.png` (synthetic data only).

## LibreOffice pinned (PO, 2026-12-16)

The `cv` target pins `libreoffice-writer=4:26.8.3.1-0+deb13u1` (Debian 13 trixie, the base of `python:3.11-slim`); `fonts-crosextra-carlito` 20230309-2 and `poppler-utils` 25.03.0-5+deb13u4 were the candidates at the time (not pinned: they do not change layout). When Debian replaces the pinned version the build fails loudly; bumping the pin is a deliberate change followed by a re-render of the synthetic fixture (a test compares its page count and word sequence with the recorded ones).
